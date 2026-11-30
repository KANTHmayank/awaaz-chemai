"""ReportLab A4 GST Tax Invoice and 2-Column Dispatch Stickers PDF generators."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.graphics.barcode.code128 import Code128
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.schemas import InvoiceDraft, StickerItem
from app.services.billing import calculate_invoice, get_missing_rate_products
from app.services.stickers import generate_stickers

_DEJAVU_REGULAR_CANDIDATES = (
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/usr/share/fonts/dejavu/DejaVuSans.ttf"),
    Path(r"C:\Windows\Fonts\DejaVuSans.ttf"),
)
_DEJAVU_BOLD_CANDIDATES = (
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    Path("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"),
    Path(r"C:\Windows\Fonts\DejaVuSans-Bold.ttf"),
)

_SLATE_DARK = colors.HexColor("#0F172A")
_SLATE_MUTED = colors.HexColor("#475569")
_SLATE_BORDER = colors.HexColor("#CBD5E1")
_SLATE_BG = colors.HexColor("#F8FAFC")
_EMERALD_DARK = colors.HexColor("#065F46")
_EMERALD_BG = colors.HexColor("#ECFDF5")


class ExportValidationError(ValueError):
    """Raised when an invoice draft cannot be safely exported to PDF."""


@dataclass(frozen=True)
class FontConfig:
    """Resolved PDF font family and safe currency prefix."""

    regular: str
    bold: str
    currency: str


def resolve_font_config() -> FontConfig:
    """Register DejaVuSans when available for Rupee glyph, else fall back to Helvetica + 'Rs. '."""
    regular_path = next((p for p in _DEJAVU_REGULAR_CANDIDATES if p.is_file()), None)
    bold_path = next((p for p in _DEJAVU_BOLD_CANDIDATES if p.is_file()), None)

    if regular_path and bold_path:
        try:
            registered = set(pdfmetrics.getRegisteredFontNames())
            if "DejaVuSans" not in registered:
                pdfmetrics.registerFont(TTFont("DejaVuSans", str(regular_path)))
            if "DejaVuSans-Bold" not in registered:
                pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(bold_path)))
            registerFontFamily("DejaVuSans", normal="DejaVuSans", bold="DejaVuSans-Bold")
            return FontConfig(regular="DejaVuSans", bold="DejaVuSans-Bold", currency="₹")
        except Exception:
            pass

    return FontConfig(regular="Helvetica", bold="Helvetica-Bold", currency="Rs. ")


def format_currency(amount: float, currency_prefix: str) -> str:
    """Format monetary amount deterministically without glyph issues."""
    if amount < 0:
        return f"-{currency_prefix}{abs(amount):,.2f}"
    return f"{currency_prefix}{amount:,.2f}"


def validate_exportable_draft(draft: InvoiceDraft) -> InvoiceDraft:
    """Ensure draft has items and non-zero rates, then return deterministically recalculated draft."""
    if not draft.items:
        raise ExportValidationError("Cannot export PDF: invoice has no items.")

    invalid_qty = [item.product_name for item in draft.items if item.quantity <= 0]
    if invalid_qty:
        raise ExportValidationError(
            f"Cannot export PDF: quantity must be greater than 0 for {', '.join(invalid_qty)}."
        )

    missing_rates = get_missing_rate_products(draft)
    if missing_rates:
        raise ExportValidationError(
            f"Cannot export PDF: missing or zero rate for {', '.join(missing_rates)}."
        )

    return calculate_invoice(draft)


def _format_pack_cell(quantity: int, container_type: str, pack_size: float, unit: str) -> str:
    pack_str = f"{pack_size:g} {unit}".strip()
    container = container_type.strip() or "Unit"
    return f"{quantity} {container} x {pack_str}"


def _format_qty_cell(total_quantity: float, unit: str) -> str:
    return f"{total_quantity:g} {unit}".strip()


def generate_invoice_pdf(draft: InvoiceDraft) -> bytes:
    """Generate a print-ready A4 GST Tax Invoice PDF for the validated draft."""
    recalculated = validate_exportable_draft(draft)
    fonts = resolve_font_config()

    buf = BytesIO()
    margin = 14 * mm
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=margin,
        title=f"GST Tax Invoice {recalculated.invoice_number}",
        author=recalculated.supplier.get("name", "AquaPure Chemicals"),
    )

    content_width = A4[0] - (2 * margin)  # 182 mm on A4

    style_normal = ParagraphStyle(
        "ChemNormal",
        fontName=fonts.regular,
        fontSize=9,
        leading=12.5,
        textColor=_SLATE_DARK,
        alignment=TA_LEFT,
    )
    style_muted = ParagraphStyle(
        "ChemMuted",
        fontName=fonts.regular,
        fontSize=8.5,
        leading=11.5,
        textColor=_SLATE_MUTED,
        alignment=TA_LEFT,
    )
    style_right = ParagraphStyle(
        "ChemRight",
        fontName=fonts.regular,
        fontSize=9,
        leading=12.5,
        textColor=_SLATE_DARK,
        alignment=TA_RIGHT,
    )
    style_right_bold = ParagraphStyle(
        "ChemRightBold",
        fontName=fonts.bold,
        fontSize=9.5,
        leading=13,
        textColor=_SLATE_DARK,
        alignment=TA_RIGHT,
    )
    style_supplier = ParagraphStyle(
        "ChemSupplier",
        fontName=fonts.bold,
        fontSize=15,
        leading=18,
        textColor=_EMERALD_DARK,
        alignment=TA_LEFT,
    )
    style_invoice_title = ParagraphStyle(
        "ChemInvoiceTitle",
        fontName=fonts.bold,
        fontSize=14,
        leading=17,
        textColor=_SLATE_DARK,
        alignment=TA_RIGHT,
    )

    supplier = recalculated.supplier or {}
    supplier_name = escape(supplier.get("name", "AquaPure Chemicals"))
    supplier_addr = escape(supplier.get("address", "Industrial Area, Faridabad, Haryana"))
    supplier_gstin = escape(supplier.get("gstin", "06AABCA1234F1Z5"))

    gst_mode_label = (
        "Intra-State (CGST 9% + SGST 9%)"
        if recalculated.gst_mode == "CGST_SGST"
        else "Inter-State (IGST 18%)"
    )

    header_left = Paragraph(
        f"{supplier_name}<br/>"
        f'<font name="{fonts.regular}" size="8.5" color="#475569">{supplier_addr}<br/>'
        f"GSTIN: <b>{supplier_gstin}</b></font>",
        style_supplier,
    )
    header_right = Paragraph(
        f"TAX INVOICE<br/>"
        f'<font name="{fonts.regular}" size="8.5" color="#475569">'
        f"Invoice No: <b>{escape(recalculated.invoice_number)}</b><br/>"
        f"Date: <b>{escape(recalculated.invoice_date)}</b><br/>"
        f"Supply: {escape(gst_mode_label)}</font>",
        style_invoice_title,
    )

    header_table = Table(
        [[header_left, header_right]],
        colWidths=[content_width * 0.56, content_width * 0.44],
    )
    header_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (-1, -1), _SLATE_BG),
                ("BOX", (0, 0), (-1, -1), 0.75, _SLATE_BORDER),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
            ]
        )
    )

    # Buyer details box
    party = recalculated.party
    buyer_name = escape(party.name) if party else "Walk-in / Unassigned Party"
    buyer_addr_parts = [p for p in [party.address if party else "", party.city if party else "", party.state if party else ""] if p]
    buyer_addr = escape(", ".join(buyer_addr_parts)) if buyer_addr_parts else "Address not specified"
    buyer_gstin = escape(party.gstin) if (party and party.gstin) else "Unregistered / N/A"
    buyer_state_code = escape(party.state_code) if (party and party.state_code) else (
        escape(party.gstin[:2]) if (party and len(party.gstin) >= 2) else "N/A"
    )

    buyer_table = Table(
        [
            [
                Paragraph(f'<font name="{fonts.bold}" size="8.5" color="#065F46">BILL TO / BUYER DETAILS</font>', style_normal),
                Paragraph(f'<font name="{fonts.bold}" size="8.5" color="#065F46">PLACE OF SUPPLY &amp; TAX REGIME</font>', style_normal),
            ],
            [
                Paragraph(
                    f"<b>{buyer_name}</b><br/>{buyer_addr}<br/>"
                    f"Buyer GSTIN: <b>{buyer_gstin}</b>",
                    style_normal,
                ),
                Paragraph(
                    f"State Code: <b>{buyer_state_code}</b><br/>"
                    f"Supplier State Code: <b>{escape(supplier.get('state_code', '06'))}</b><br/>"
                    f"Tax Mode: <b>{escape(recalculated.gst_mode)}</b>",
                    style_normal,
                ),
            ],
        ],
        colWidths=[content_width * 0.60, content_width * 0.40],
    )
    buyer_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (-1, 0), _EMERALD_BG),
                ("BOX", (0, 0), (-1, -1), 0.75, _SLATE_BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, _SLATE_BORDER),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )

    # Itemized table
    col_widths = [8 * mm, 54 * mm, 22 * mm, 30 * mm, 20 * mm, 23 * mm, 25 * mm]
    item_rows: list[list[Any]] = [
        [
            Paragraph(f"<b>#</b>", style_normal),
            Paragraph(f"<b>Chemical</b>", style_normal),
            Paragraph(f"<b>HSN</b>", style_normal),
            Paragraph(f"<b>Pack</b>", style_normal),
            Paragraph(f"<b>Qty</b>", style_right),
            Paragraph(f"<b>Rate</b>", style_right),
            Paragraph(f"<b>Amount</b>", style_right),
        ]
    ]

    for idx, item in enumerate(recalculated.items, start=1):
        chem_name = escape(item.product_name)
        pack_text = escape(_format_pack_cell(item.quantity, item.container_type, item.pack_size, item.unit))
        qty_text = escape(_format_qty_cell(item.total_quantity, item.unit))
        rate_val = float(item.rate or 0.0)
        rate_text = escape(f"{format_currency(rate_val, fonts.currency)}/{item.unit}")
        amt_text = escape(format_currency(item.line_total, fonts.currency))

        item_rows.append(
            [
                Paragraph(str(idx), style_normal),
                Paragraph(f"<b>{chem_name}</b>", style_normal),
                Paragraph(escape(item.hsn_code or "-"), style_normal),
                Paragraph(pack_text, style_normal),
                Paragraph(qty_text, style_right),
                Paragraph(rate_text, style_right),
                Paragraph(f"<b>{amt_text}</b>", style_right),
            ]
        )

    item_rows[0] = [
        Paragraph(f'<font name="{fonts.bold}" color="#FFFFFF">#</font>', style_normal),
        Paragraph(f'<font name="{fonts.bold}" color="#FFFFFF">Chemical</font>', style_normal),
        Paragraph(f'<font name="{fonts.bold}" color="#FFFFFF">HSN</font>', style_normal),
        Paragraph(f'<font name="{fonts.bold}" color="#FFFFFF">Pack</font>', style_normal),
        Paragraph(f'<font name="{fonts.bold}" color="#FFFFFF">Qty</font>', style_right),
        Paragraph(f'<font name="{fonts.bold}" color="#FFFFFF">Rate</font>', style_right),
        Paragraph(f'<font name="{fonts.bold}" color="#FFFFFF">Amount</font>', style_right),
    ]
    items_table = Table(item_rows, colWidths=col_widths, repeatRows=1)
    item_style_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), _SLATE_DARK),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOX", (0, 0), (-1, -1), 0.75, _SLATE_BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, _SLATE_BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]
    for row_idx in range(1, len(item_rows)):
        if row_idx % 2 == 0:
            item_style_cmds.append(("BACKGROUND", (0, row_idx), (-1, row_idx), _SLATE_BG))
    items_table.setStyle(TableStyle(item_style_cmds))

    # Totals summary rows (dynamic CGST/SGST vs IGST)
    summary_rows: list[list[Any]] = [
        [
            Paragraph("Subtotal", style_normal),
            Paragraph(escape(format_currency(recalculated.subtotal, fonts.currency)), style_right),
        ],
        [
            Paragraph(f"Discount ({recalculated.discount_percent:g}%)", style_normal),
            Paragraph(
                escape(
                    f"-{format_currency(recalculated.discount_amount, fonts.currency)}"
                    if recalculated.discount_amount > 0
                    else format_currency(0.0, fonts.currency)
                ),
                style_right,
            ),
        ],
        [
            Paragraph("<b>Taxable Value</b>", style_normal),
            Paragraph(f"<b>{escape(format_currency(recalculated.taxable_amount, fonts.currency))}</b>", style_right),
        ],
    ]

    if recalculated.gst_mode == "CGST_SGST":
        summary_rows.append(
            [
                Paragraph(f"CGST ({recalculated.cgst_rate:g}%)", style_normal),
                Paragraph(escape(format_currency(recalculated.cgst_amount, fonts.currency)), style_right),
            ]
        )
        summary_rows.append(
            [
                Paragraph(f"SGST ({recalculated.sgst_rate:g}%)", style_normal),
                Paragraph(escape(format_currency(recalculated.sgst_amount, fonts.currency)), style_right),
            ]
        )
    else:
        summary_rows.append(
            [
                Paragraph(f"IGST ({recalculated.igst_rate:g}%)", style_normal),
                Paragraph(escape(format_currency(recalculated.igst_amount, fonts.currency)), style_right),
            ]
        )

    grand_total_row_idx = len(summary_rows)
    summary_rows.append(
        [
            Paragraph(f'<font name="{fonts.bold}" size="10.5" color="#065F46">Grand Total</font>', style_normal),
            Paragraph(
                f'<font name="{fonts.bold}" size="10.5" color="#065F46">'
                f"{escape(format_currency(recalculated.grand_total, fonts.currency))}</font>",
                style_right_bold,
            ),
        ]
    )

    totals_subtable = Table(
        summary_rows,
        colWidths=[content_width * 0.25, content_width * 0.21],
    )
    totals_subtable.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BOX", (0, 0), (-1, -1), 0.75, _SLATE_BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, _SLATE_BORDER),
                ("BACKGROUND", (0, grand_total_row_idx), (-1, grand_total_row_idx), _EMERALD_BG),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )

    notes_cell = Paragraph(
        "<b>Terms &amp; Declaration:</b><br/>"
        "1. Goods dispatched in sealed chemical containers.<br/>"
        "2. Certified that particulars are true and correct under GST.<br/>"
        "3. Subject to Faridabad Jurisdiction.<br/><br/>"
        f"<b>For {supplier_name}</b><br/>"
        '<font size="8" color="#475569">Authorised Signatory</font>',
        style_muted,
    )

    bottom_grid = Table(
        [[notes_cell, totals_subtable]],
        colWidths=[content_width * 0.54, content_width * 0.46],
    )
    bottom_grid.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (0, 0), 2),
                ("RIGHTPADDING", (0, 0), (0, 0), 10),
                ("LEFTPADDING", (1, 0), (1, 0), 0),
                ("RIGHTPADDING", (1, 0), (1, 0), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )

    story = [
        header_table,
        Spacer(1, 6 * mm),
        buyer_table,
        Spacer(1, 6 * mm),
        items_table,
        Spacer(1, 6 * mm),
        bottom_grid,
    ]
    doc.build(story)
    return buf.getvalue()


def _format_card_badge(sticker: StickerItem) -> str:
    prefix = sticker.container_type.strip().upper() or "UNIT"
    return f"{prefix} {sticker.label_index} OF {sticker.label_total}"


def _truncate_text(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return f"{text[: max_chars - 3].rstrip()}..."


def _draw_sticker_card(
    c: canvas.Canvas,
    x: float,
    y: float,
    width: float,
    height: float,
    sticker: StickerItem,
    dispatch_date: str,
    fonts: FontConfig,
) -> None:
    """Render one bordered chemical dispatch sticker card with drawn Code 128 barcode."""
    pad = 4 * mm
    header_h = 8.5 * mm

    # Card background & crisp border
    c.saveState()
    c.setFillColor(colors.white)
    c.setStrokeColor(_SLATE_DARK)
    c.setLineWidth(1.0)
    c.roundRect(x, y, width, height, radius=2.5 * mm, stroke=1, fill=1)

    # Top badge header strip
    c.setFillColor(_SLATE_DARK)
    c.roundRect(x, y + height - header_h, width, header_h, radius=2.5 * mm, stroke=0, fill=1)
    # Square off bottom corners of header strip
    c.rect(x, y + height - header_h, width, 3 * mm, stroke=0, fill=1)

    badge_text = _format_card_badge(sticker)
    c.setFillColor(colors.white)
    c.setFont(fonts.bold, 10.5)
    c.drawString(x + pad, y + height - header_h + 2.6 * mm, badge_text)

    c.setFont(fonts.regular, 8)
    c.drawRightString(x + width - pad, y + height - header_h + 2.8 * mm, sticker.invoice_number)

    # Chemical name + HSN
    cursor_y = y + height - header_h - 5.5 * mm
    c.setFillColor(_SLATE_DARK)
    c.setFont(fonts.bold, 11)
    c.drawString(x + pad, cursor_y, _truncate_text(sticker.product_name, 28))

    if sticker.hsn_code:
        c.setFillColor(_SLATE_MUTED)
        c.setFont(fonts.regular, 7.5)
        c.drawRightString(x + width - pad, cursor_y + 0.5 * mm, f"HSN: {sticker.hsn_code}")

    # Pack weight
    cursor_y -= 5.2 * mm
    c.setFillColor(_EMERALD_DARK)
    c.setFont(fonts.bold, 9.5)
    c.drawString(x + pad, cursor_y, f"Pack Weight: {sticker.pack_display}")

    # Party name
    cursor_y -= 4.8 * mm
    c.setFillColor(_SLATE_DARK)
    c.setFont(fonts.regular, 8.5)
    c.drawString(x + pad, cursor_y, f"Party: {_truncate_text(sticker.party_name, 34)}")

    # Batch code & dispatch date
    cursor_y -= 4.6 * mm
    batch_code = f"BATCH-{sticker.invoice_number}-{sticker.sticker_id}"
    c.setFillColor(_SLATE_MUTED)
    c.setFont(fonts.regular, 7.5)
    c.drawString(x + pad, cursor_y, f"Batch: {batch_code}")
    c.drawRightString(x + width - pad, cursor_y, f"Date: {dispatch_date}")

    # Divider above barcode
    divider_y = y + 16.5 * mm
    c.setStrokeColor(_SLATE_BORDER)
    c.setLineWidth(0.5)
    c.line(x + pad, divider_y, x + width - pad, divider_y)

    # Drawn Code 128 barcode bars + human-readable barcode text
    barcode = Code128(
        sticker.barcode_value,
        barHeight=8.5 * mm,
        barWidth=0.72,
        humanReadable=False,
    )
    barcode_x = x + (width - barcode.width) / 2.0
    barcode_y = y + 6.2 * mm
    barcode.drawOn(c, barcode_x, barcode_y)

    c.setFillColor(_SLATE_DARK)
    c.setFont(fonts.regular, 7.5)
    c.drawCentredString(x + width / 2.0, y + 2.5 * mm, sticker.barcode_value)
    c.restoreState()


def generate_stickers_pdf(draft: InvoiceDraft) -> bytes:
    """Generate an A4 2-column Dispatch Stickers Sheet PDF with drawn barcode bars."""
    recalculated = validate_exportable_draft(draft)
    stickers = generate_stickers(recalculated)
    if not stickers:
        raise ExportValidationError("Cannot export stickers PDF: no dispatch stickers generated.")

    fonts = resolve_font_config()
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"Dispatch Stickers {recalculated.invoice_number}")
    c.setAuthor(recalculated.supplier.get("name", "AquaPure Chemicals"))

    page_w, page_h = A4
    margin_x = 12 * mm
    margin_y = 12 * mm
    col_gap = 8 * mm
    row_gap = 6 * mm
    cols = 2
    rows_per_page = 4
    per_page = cols * rows_per_page

    card_w = (page_w - 2 * margin_x - col_gap) / cols
    card_h = (page_h - 2 * margin_y - (rows_per_page - 1) * row_gap) / rows_per_page

    for idx, sticker in enumerate(stickers):
        pos_in_page = idx % per_page
        if idx > 0 and pos_in_page == 0:
            c.showPage()

        col = pos_in_page % cols
        row = pos_in_page // cols

        card_x = margin_x + col * (card_w + col_gap)
        card_y = page_h - margin_y - (row + 1) * card_h - row * row_gap

        _draw_sticker_card(
            c=c,
            x=card_x,
            y=card_y,
            width=card_w,
            height=card_h,
            sticker=sticker,
            dispatch_date=recalculated.invoice_date,
            fonts=fonts,
        )

    c.save()
    return buf.getvalue()
