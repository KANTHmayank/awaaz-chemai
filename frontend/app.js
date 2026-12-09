/* Awaaz ChemAI Frontend Controller */
(() => {
  "use strict";

  const DEFAULT_TRANSCRIPT_HINT =
    "Say or type an order or question, e.g. “Kaun-kaun se items available hain?” or “Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180…”";

  const PROCESSING_PROFILES = {
    audio_auto: {
      badge: "Voice Analysis",
      micSub: "Listening & understanding your voice",
      shimmerCards: false,
      stages: [
        {
          delayMs: 0,
          title: "Aapki awaaz transcribe ho rahi hai...",
          sub: "Converting your voice input into Hinglish text",
        },
        {
          delayMs: 1200,
          title: "Aapka sawaal ya command samajh rahe hain...",
          sub: "Detecting whether this is a catalogue query, rate check, edit, or order",
        },
        {
          delayMs: 2800,
          title: "Aapke input ke hisaab se jawaab taiyaar ho raha hai...",
          sub: "Preparing the right action & Hindi response",
        },
      ],
    },
    catalogue_inquiry: {
      badge: "Catalogue Lookup",
      micSub: "Checking available chemicals",
      shimmerCards: false,
      stages: [
        {
          delayMs: 0,
          title: "Available items ka sawaal samajh rahe hain...",
          sub: "Understanding your catalogue inquiry (bill unchanged)",
        },
        {
          delayMs: 700,
          title: "Chemical catalogue aur pack sizes check ho rahe hain...",
          sub: "Looking up available products & standard rates",
        },
        {
          delayMs: 1800,
          title: "Available items ki list taiyaar ho rahi hai...",
          sub: "Preparing your text & Hindi voice reply",
        },
      ],
    },
    rate_inquiry: {
      badge: "Rate Check",
      micSub: "Checking standard catalogue rate",
      shimmerCards: false,
      stages: [
        {
          delayMs: 0,
          title: "Rate inquiry samajh rahe hain...",
          sub: "Reading your price question (bill unchanged)",
        },
        {
          delayMs: 700,
          title: "Catalogue se standard rate check ho raha hai...",
          sub: "Fetching exact unit rate & pack details",
        },
        {
          delayMs: 1800,
          title: "Rate ka jawaab taiyaar ho raha hai...",
          sub: "Preparing price response",
        },
      ],
    },
    general_inquiry: {
      badge: "General Query",
      micSub: "Preparing your answer",
      shimmerCards: false,
      stages: [
        {
          delayMs: 0,
          title: "Aapka sawaal samajh rahe hain...",
          sub: "Understanding your question (bill unchanged)",
        },
        {
          delayMs: 700,
          title: "Master data se sahi jaankari nikal rahe hain...",
          sub: "Checking catalogue, parties & capabilities",
        },
        {
          delayMs: 1800,
          title: "Jawaab taiyaar ho raha hai...",
          sub: "Finalizing response",
        },
      ],
    },
    remove_item: {
      badge: "Remove Item",
      micSub: "Updating draft items",
      shimmerCards: true,
      stages: [
        {
          delayMs: 0,
          title: "Hatane wala item pehchan rahe hain...",
          sub: "Identifying item to remove from active draft",
        },
        {
          delayMs: 800,
          title: "Bill se item hata kar GST aur stickers update ho rahe hain...",
          sub: "Recalculating invoice & dispatch labels",
        },
        {
          delayMs: 2000,
          title: "Updated total confirmation taiyaar ho rahi hai...",
          sub: "Finalizing response",
        },
      ],
    },
    patch_draft: {
      badge: "Draft Update",
      micSub: "Updating active invoice draft",
      shimmerCards: true,
      stages: [
        {
          delayMs: 0,
          title: "Bill mein badlaav samajh rahe hain...",
          sub: "Reading your requested edit",
        },
        {
          delayMs: 900,
          title: "Naya rate/quantity aur GST recalculate ho raha hai...",
          sub: "Recalculating GST totals & dispatch stickers",
        },
        {
          delayMs: 2200,
          title: "Updated bill summary taiyaar ho rahi hai...",
          sub: "Finalizing confirmation",
        },
      ],
    },
    reset: {
      badge: "Reset Draft",
      micSub: "Clearing current draft",
      shimmerCards: true,
      stages: [
        {
          delayMs: 0,
          title: "Reset command samajh rahe hain...",
          sub: "Clearing active draft",
        },
        {
          delayMs: 700,
          title: "Naya blank draft taiyaar ho raha hai...",
          sub: "Preparing fresh invoice",
        },
        {
          delayMs: 1600,
          title: "Confirmation taiyaar ho rahi hai...",
          sub: "Finalizing",
        },
      ],
    },
    confirm_order: {
      badge: "Confirm Order",
      micSub: "Confirming & saving invoice to history",
      shimmerCards: false,
      stages: [
        {
          delayMs: 0,
          title: "Order confirmation samajh rahe hain...",
          sub: "Verifying active invoice items & rates",
        },
        {
          delayMs: 700,
          title: "Invoice History mein save ho raha hai...",
          sub: "Saving confirmed bill & preparing PDFs",
        },
        {
          delayMs: 1800,
          title: "Confirmation reply taiyaar ho rahi hai...",
          sub: "Finalizing order confirmation",
        },
      ],
    },
    new_order: {
      badge: "GST Order",
      micSub: "Preparing invoice & dispatch stickers",
      shimmerCards: true,
      stages: [
        {
          delayMs: 0,
          title: "Order details extract ho rahi hain...",
          sub: "Extracting party, chemicals, quantity & rates",
        },
        {
          delayMs: 1100,
          title: "GST aur box/drum stickers calculate ho rahe hain...",
          sub: "Computing deterministic GST totals & dispatch labels",
        },
        {
          delayMs: 2600,
          title: "Bill confirmation taiyaar ho rahi hai...",
          sub: "Finalizing invoice summary",
        },
      ],
    },
  };

  const INTENT_META = {
    catalogue_inquiry: {
      label: "Catalogue Inquiry",
      pillClass: "bg-sky-50 border border-sky-200 text-sky-900",
    },
    rate_inquiry: {
      label: "Rate Check",
      pillClass: "bg-sky-50 border border-sky-200 text-sky-900",
    },
    general_inquiry: {
      label: "General Info",
      pillClass: "bg-indigo-50 border border-indigo-200 text-indigo-900",
    },
    confirm_order: {
      badge: "Confirm Order",
      micSub: "Confirming & saving invoice to history",
      shimmerCards: false,
      stages: [
        {
          delayMs: 0,
          title: "Order confirmation samajh rahe hain...",
          sub: "Verifying active invoice items & rates",
        },
        {
          delayMs: 700,
          title: "Invoice History mein save ho raha hai...",
          sub: "Saving confirmed bill & preparing PDFs",
        },
        {
          delayMs: 1800,
          title: "Confirmation reply taiyaar ho rahi hai...",
          sub: "Finalizing order confirmation",
        },
      ],
    },
    new_order: {
      label: "New GST Order",
      pillClass: "bg-emerald-50 border border-emerald-200 text-emerald-900",
    },
    patch_draft: {
      label: "Draft Update",
      pillClass: "bg-emerald-50 border border-emerald-200 text-emerald-900",
    },
    remove_item: {
      label: "Item Removed",
      pillClass: "bg-amber-50 border border-amber-300 text-amber-900",
    },
    confirm_order: {
      label: "Order Confirmed",
      pillClass: "bg-emerald-100 border border-emerald-400 text-emerald-950",
    },
    reset: {
      label: "Draft Reset",
      pillClass: "bg-slate-100 border border-slate-300 text-slate-800",
    },
  };

  const DEMO_SAMPLES = [
    {
      label: "Try Sample (1/4)",
      transcript:
        "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180, 2 drum Hindion-7002 25kg rate 210, 5% discount, 18% GST",
    },
    {
      label: "Try Sample (2/4)",
      transcript: "Hindion-7002 ka rate 220 kar do",
    },
    {
      label: "Try Sample (3/4)",
      transcript: "Metro Aqua Solutions, 3 dabbe Antiscalant 25kg",
    },
    {
      label: "Try Sample (4/4)",
      transcript: "Apex Utilities Noida, 2 drum Hindion 25kg rate 210",
    },
  ];

  const state = {
    currentDraft: null,
    stickers: [],
    stickerIndex: 0,
    stickerSlideDir: "next",
    sampleIndex: 0,
    changedFields: [],
    missingFields: [],
    ambiguities: [],
    lastTranscript: "",
    spokenReply: "",
    spokenReplyHi: "",
    lastIntent: null,
    thinkingSteps: [],
    orderConfirmed: false,
    activeProcessingProfile: "audio_auto",
    ttsMuted: false,
    ttsAbortController: null,
    activeAudio: null,
    activeAudioUrl: null,
    sttLang: "hi-IN",
    isListening: false,
    spaceHeld: false,
    spaceStopTimer: null,
    userStoppedManually: false,
    suppressSubmitOnStop: false,
    captureMode: null,
    recognition: null,
    mediaRecorder: null,
    mediaStream: null,
    mediaChunks: [],
    recordingPendingStart: false,
    captureCancelledBeforeStart: false,
    isUploadingAudio: false,
    finalTranscriptBuffer: "",
    lastInterimTranscript: "",
    recognitionErrorOccurred: false,
    keyConfigured: false,
    splashActive: false,
    isProcessingOrder: false,
    processingTimers: [],
    processingRequestId: 0,
    historyDrawerOpen: false,
    historyItems: [],
    historyTotalCount: 0,
    historySearchTimer: null,
    nextInvoiceNumber: "INV-2026-001",
  };

  // DOM References
  const el = {
    launchSplash: document.getElementById("launch-splash"),
    splashLogoBadge: document.getElementById("splash-logo-badge"),
    headerLogoIcon: document.getElementById("header-logo-icon"),

    enginePill: document.getElementById("engine-status-pill-desktop"),
    enginePing: document.getElementById("engine-status-ping"),
    engineDot: document.getElementById("engine-status-dot"),
    engineText: document.getElementById("engine-status-text"),
    enginePillMobile: document.getElementById("engine-status-pill"),
    enginePingMobile: document.getElementById("engine-status-ping-m"),
    engineDotMobile: document.getElementById("engine-status-dot-m"),
    engineTextMobile: document.getElementById("engine-status-text-m"),

    trySampleBtn: document.getElementById("try-sample-btn"),
    trySampleLabel: document.getElementById("try-sample-label"),
    historyBtn: document.getElementById("history-btn"),
    historyCount: document.getElementById("history-count"),
    resetBtn: document.getElementById("reset-btn"),
    voiceClearBtn: document.getElementById("voice-clear-btn"),

    historyBackdrop: document.getElementById("history-backdrop"),
    historyDrawer: document.getElementById("history-drawer"),
    historyCloseBtn: document.getElementById("history-close-btn"),
    historyDrawerBadge: document.getElementById("history-drawer-badge"),
    historySearchInput: document.getElementById("history-search-input"),
    historyDateFrom: document.getElementById("history-date-from"),
    historyDateTo: document.getElementById("history-date-to"),
    historyClearFiltersBtn: document.getElementById("history-clear-filters-btn"),
    historyLoading: document.getElementById("history-loading"),
    historyEmptyState: document.getElementById("history-empty-state"),
    historyList: document.getElementById("history-list"),

    micTrigger: document.getElementById("mic-trigger"),
    micBtn: document.getElementById("mic-btn"),
    micIcon: document.getElementById("mic-icon"),
    micLabel: document.getElementById("mic-label"),
    micSublabel: document.getElementById("mic-sublabel"),
    equalizer: document.getElementById("voice-equalizer"),

    transcriptText: document.getElementById("transcript-text"),
    editVoiceBtn: document.getElementById("edit-voice-btn"),
    voiceTextForm: document.getElementById("voice-text-form"),
    voiceTextInput: document.getElementById("voice-text-input"),
    voiceSubmitBtn: document.getElementById("voice-submit-btn"),

    sttLangBtn: document.getElementById("stt-lang-btn"),
    ttsToggleBtn: document.getElementById("tts-toggle-btn"),
    ttsToggleIcon: document.getElementById("tts-toggle-icon"),
    ttsToggleLabel: document.getElementById("tts-toggle-label"),

    aiReplyBanner: document.getElementById("ai-reply-banner"),
    aiReplyText: document.getElementById("ai-reply-text"),
    aiThinkingTrace: document.getElementById("ai-thinking-trace"),
    aiIntentPill: document.getElementById("ai-intent-pill"),
    aiThinkingStepsList: document.getElementById("ai-thinking-steps-list"),
    speakingBadge: document.getElementById("speaking-badge"),
    ambiguityBar: document.getElementById("ambiguity-bar"),
    ambiguityPills: document.getElementById("ambiguity-pills"),
    confirmedActionsBar: document.getElementById("confirmed-actions-bar"),
    confirmedDownloadInvoiceBtn: document.getElementById("confirmed-download-invoice-btn"),
    confirmedDownloadStickersBtn: document.getElementById("confirmed-download-stickers-btn"),
    confirmedShareWaBtn: document.getElementById("confirmed-share-wa-btn"),

    processingStepper: document.getElementById("processing-stepper"),
    processingIntentBadge: document.getElementById("processing-intent-badge"),
    processingStageTitle: document.getElementById("processing-stage-title"),
    processingStageSub: document.getElementById("processing-stage-sub"),
    procDots: [
      document.getElementById("proc-dot-1"),
      document.getElementById("proc-dot-2"),
      document.getElementById("proc-dot-3"),
    ],
    invoiceCard: document.getElementById("invoice-card"),
    stickersCard: document.getElementById("stickers-card"),

    invoiceStatusBadge: document.getElementById("invoice-status-badge"),
    gstModeBadge: document.getElementById("gst-mode-badge"),
    invoiceNumber: document.getElementById("invoice-number"),
    invoiceDate: document.getElementById("invoice-date"),
    partyCard: document.getElementById("party-card"),
    partyName: document.getElementById("party-name"),
    partyAddress: document.getElementById("party-address"),
    partyGstin: document.getElementById("party-gstin"),
    partyState: document.getElementById("party-state"),
    itemsTbody: document.getElementById("invoice-items-tbody"),

    subtotalVal: document.getElementById("subtotal-val"),
    discountRow: document.getElementById("discount-row"),
    discountTrigger: document.getElementById("discount-percent-trigger"),
    discountAmountVal: document.getElementById("discount-amount-val"),
    taxableVal: document.getElementById("taxable-val"),
    gstRows: document.getElementById("gst-rows"),
    grandTotalVal: document.getElementById("grand-total-val"),

    exportGuardHint: document.getElementById("export-guard-hint"),
    exportGuardHintText: document.getElementById("export-guard-hint-text"),
    downloadInvoiceBtn: document.getElementById("download-invoice-btn"),
    shareWhatsappBtn: document.getElementById("share-whatsapp-btn"),

    stickerCountBadge: document.getElementById("sticker-count-badge"),
    stickerPrevBtn: document.getElementById("sticker-prev-btn"),
    stickerNextBtn: document.getElementById("sticker-next-btn"),
    stickerCounter: document.getElementById("sticker-counter"),
    stickerEmptyState: document.getElementById("sticker-empty-state"),
    stickerPreviewCard: document.getElementById("sticker-preview-card"),
    stickerUnitHeading: document.getElementById("sticker-unit-heading"),
    stickerPartyName: document.getElementById("sticker-party-name"),
    stickerDate: document.getElementById("sticker-date"),
    stickerHsn: document.getElementById("sticker-hsn"),
    stickerBarcodeSvg: document.getElementById("sticker-barcode-svg"),
    stickerBarcodeText: document.getElementById("sticker-barcode-text"),
    stickerSummaryPill: document.getElementById("sticker-summary-pill"),
    downloadStickersBtn: document.getElementById("download-stickers-btn"),
    downloadStickersLabel: document.getElementById("download-stickers-label"),

    toastContainer: document.getElementById("toast-container"),
  };

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatINR(amount) {
    const num = Number(amount || 0);
    return (
      "₹" +
      num.toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })
    );
  }

  function formatRate(rate) {
    const num = Number(rate);
    if (!Number.isFinite(num) || num <= 0) return null;
    return Number.isInteger(num)
      ? `₹${num.toLocaleString("en-IN")}`
      : `₹${num.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  }

  function pluralizeContainer(containerType, qty) {
    const base = (containerType || "Unit").trim();
    if (qty === 1) return base;
    if (base.toLowerCase() === "box") return "Boxes";
    return `${base}s`;
  }

  function animateElement(node, className) {
    if (!node) return;
    node.classList.remove(className);
    void node.offsetWidth;
    node.classList.add(className);
  }

  function showToast(message, variant = "amber") {
    const isError = variant === "error";
    const isSuccess = variant === "success";
    const bgClass = isError
      ? "bg-red-50 border-red-300 text-red-900"
      : isSuccess
      ? "bg-emerald-50 border-emerald-300 text-emerald-950"
      : "bg-amber-50 border-amber-300 text-amber-900";
    const iconColor = isError ? "text-red-600" : isSuccess ? "text-primary" : "text-amber-600";
    const iconName = isError ? "error" : isSuccess ? "check_circle" : "warning";

    const toast = document.createElement("div");
    toast.className = `toast-enter pointer-events-auto flex items-start gap-2.5 p-3.5 rounded-xl border shadow-lg ${bgClass}`;
    toast.innerHTML = `
      <span class="material-symbols-outlined text-[20px] shrink-0 ${iconColor}">${iconName}</span>
      <div class="text-body-sm font-medium flex-1">${escapeHtml(message)}</div>
      <button type="button" class="text-current opacity-60 hover:opacity-100" aria-label="Dismiss notification">
        <span class="material-symbols-outlined text-[16px]">close</span>
      </button>
    `;

    const closeBtn = toast.querySelector("button");
    closeBtn.addEventListener("click", () => toast.remove());
    el.toastContainer.appendChild(toast);

    window.setTimeout(() => {
      if (toast.isConnected) toast.remove();
    }, 5500);
  }

  function surfaceVoiceStatus(message, isWarning = true) {
    el.aiReplyText.innerHTML = `<strong class="font-semibold ${
      isWarning ? "text-amber-800" : "text-primary"
    }">Awaaz ChemAI:</strong> ${escapeHtml(message)}`;
    animateElement(el.aiReplyBanner, "fade-slide-enter");
    if (isWarning) {
      showToast(message, "amber");
    }
  }

  function updateEnginePill(keyConfigured, runtimeMode = null) {
    state.keyConfigured = Boolean(keyConfigured);
    const useGreen = runtimeMode ? runtimeMode === "gemini" : state.keyConfigured;

    const desktopText = useGreen
      ? "Gemini AI Active"
      : state.keyConfigured
      ? "Local Hinglish Mode (Fallback)"
      : "Local Hinglish Mode (Key not set)";
    const mobileText = useGreen
      ? "Gemini AI"
      : state.keyConfigured
      ? "Local Fallback"
      : "Local Mode";

    if (useGreen) {
      if (el.enginePill) {
        el.enginePill.className =
          "hidden md:inline-flex items-center gap-space-xs px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-300 text-emerald-900 text-label-sm font-label-sm transition-colors";
      }
      if (el.enginePing) {
        el.enginePing.className =
          "animate-ping absolute inline-flex h-full w-full rounded-full bg-primary-container opacity-75";
      }
      if (el.engineDot) {
        el.engineDot.className = "relative inline-flex rounded-full h-2 w-2 bg-primary";
      }
      if (el.engineText) el.engineText.textContent = desktopText;

      if (el.enginePillMobile) {
        el.enginePillMobile.className =
          "inline-flex md:hidden items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-300 text-emerald-900 text-[11px] font-label-sm font-semibold transition-colors max-w-[56%] truncate";
      }
      if (el.enginePingMobile) {
        el.enginePingMobile.className =
          "animate-ping absolute inline-flex h-full w-full rounded-full bg-primary-container opacity-75";
      }
      if (el.engineDotMobile) {
        el.engineDotMobile.className = "relative inline-flex rounded-full h-2 w-2 bg-primary";
      }
      if (el.engineTextMobile) el.engineTextMobile.textContent = mobileText;
    } else {
      if (el.enginePill) {
        el.enginePill.className =
          "hidden md:inline-flex items-center gap-space-xs px-2.5 py-1 rounded-full bg-amber-50 border border-amber-300 text-amber-900 text-label-sm font-label-sm transition-colors";
      }
      if (el.enginePing) {
        el.enginePing.className =
          "animate-ping absolute inline-flex h-full w-full rounded-full bg-amber-400 opacity-75";
      }
      if (el.engineDot) {
        el.engineDot.className = "relative inline-flex rounded-full h-2 w-2 bg-amber-500";
      }
      if (el.engineText) el.engineText.textContent = desktopText;

      if (el.enginePillMobile) {
        el.enginePillMobile.className =
          "inline-flex md:hidden items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-50 border border-amber-300 text-amber-900 text-[11px] font-label-sm font-semibold transition-colors max-w-[56%] truncate";
      }
      if (el.enginePingMobile) {
        el.enginePingMobile.className =
          "animate-ping absolute inline-flex h-full w-full rounded-full bg-amber-400 opacity-75";
      }
      if (el.engineDotMobile) {
        el.engineDotMobile.className = "relative inline-flex rounded-full h-2 w-2 bg-amber-500";
      }
      if (el.engineTextMobile) el.engineTextMobile.textContent = mobileText;
    }
  }

  async function fetchHealth() {
    try {
      const resp = await fetch("/api/health");
      if (!resp.ok) throw new Error("Health endpoint failed");
      const data = await resp.json();
      updateEnginePill(data.key_configured, data.engine_mode);
    } catch (_err) {
      updateEnginePill(false, "local_fallback");
    }
  }

  function setSpeakingUi(active) {
    const show = Boolean(active) && !state.ttsMuted;
    if (el.speakingBadge) {
      el.speakingBadge.classList.toggle("hidden", !show);
    }
    if (el.aiReplyBanner) {
      el.aiReplyBanner.classList.toggle("is-speaking", show);
    }
  }

  function stopCurrentTtsAudio() {
    setSpeakingUi(false);
    if (state.ttsAbortController) {
      state.ttsAbortController.abort();
      state.ttsAbortController = null;
    }
    if (state.activeAudio) {
      try {
        state.activeAudio.pause();
        state.activeAudio.currentTime = 0;
      } catch (_err) {
        // ignore audio teardown errors
      }
      state.activeAudio = null;
    }
    if (state.activeAudioUrl) {
      window.URL.revokeObjectURL(state.activeAudioUrl);
      state.activeAudioUrl = null;
    }
    if ("speechSynthesis" in window) {
      try {
        window.speechSynthesis.cancel();
      } catch (_err) {
        // ignore
      }
    }
  }

  function getVoicesAsync() {
    return new Promise((resolve) => {
      if (!("speechSynthesis" in window)) {
        resolve([]);
        return;
      }
      const existing = window.speechSynthesis.getVoices();
      if (existing && existing.length > 0) {
        resolve(existing);
        return;
      }

      let resolved = false;
      const done = () => {
        if (resolved) return;
        resolved = true;
        window.speechSynthesis.removeEventListener("voiceschanged", onChanged);
        resolve(window.speechSynthesis.getVoices() || []);
      };
      const onChanged = () => done();
      window.speechSynthesis.addEventListener("voiceschanged", onChanged);
      window.setTimeout(done, 600);
    });
  }

  function pickStrictIndianVoice(voices) {
    if (!Array.isArray(voices) || voices.length === 0) return null;

    const preferredHiNames = ["google हिन्दी", "microsoft swara", "microsoft madhur"];
    const preferredEnInNames = ["google india", "microsoft neerja", "microsoft prabhat"];

    const hiVoice =
      voices.find((v) => preferredHiNames.some((n) => v.name.toLowerCase().includes(n))) ||
      voices.find((v) => v.lang && v.lang.toLowerCase() === "hi-in") ||
      voices.find((v) => v.lang && v.lang.toLowerCase().startsWith("hi"));

    if (hiVoice) {
      return { voice: hiVoice, lang: "hi-IN" };
    }

    const enInVoice =
      voices.find((v) => preferredEnInNames.some((n) => v.name.toLowerCase().includes(n))) ||
      voices.find((v) => v.lang && v.lang.toLowerCase() === "en-in");

    if (enInVoice) {
      return { voice: enInVoice, lang: "en-IN" };
    }

    // Never fall back silently to en-US.
    return null;
  }

  async function speakWithBrowserFallback(hinglishText, hindiText) {
    if (state.ttsMuted || !("speechSynthesis" in window)) return;
    const voices = await getVoicesAsync();
    const selected = pickStrictIndianVoice(voices);
    if (!selected) {
      return;
    }

    const spokenText =
      selected.lang === "hi-IN" ? hindiText || hinglishText : hinglishText || hindiText;
    if (!spokenText) return;

    try {
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(spokenText);
      utterance.voice = selected.voice;
      utterance.lang = selected.lang;
      utterance.rate = 1.0;
      utterance.onstart = () => setSpeakingUi(true);
      utterance.onend = () => setSpeakingUi(false);
      utterance.onerror = () => setSpeakingUi(false);
      window.speechSynthesis.speak(utterance);
    } catch (_err) {
      setSpeakingUi(false);
    }
  }

  async function speakReply(hinglishText, hindiText) {
    if (state.ttsMuted) return;
    const neuralText = (hindiText || hinglishText || "").trim();
    if (!neuralText) return;

    stopCurrentTtsAudio();

    const controller = new AbortController();
    state.ttsAbortController = controller;
    const timeoutId = window.setTimeout(() => controller.abort(), 7000);

    try {
      const resp = await fetch("/api/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: neuralText,
          voice: "hi-IN-SwaraNeural",
        }),
        signal: controller.signal,
      });
      window.clearTimeout(timeoutId);

      if (!resp.ok) {
        await speakWithBrowserFallback(hinglishText, hindiText);
        return;
      }

      const blob = await resp.blob();
      if (!blob || blob.size === 0 || state.ttsMuted) {
        await speakWithBrowserFallback(hinglishText, hindiText);
        return;
      }

      const audioUrl = window.URL.createObjectURL(blob);
      const audio = new Audio(audioUrl);
      state.activeAudioUrl = audioUrl;
      state.activeAudio = audio;

      const cleanup = () => {
        if (state.activeAudio === audio) {
          setSpeakingUi(false);
          state.activeAudio = null;
        }
        if (state.activeAudioUrl === audioUrl) {
          window.URL.revokeObjectURL(audioUrl);
          state.activeAudioUrl = null;
        }
      };

      audio.addEventListener("playing", () => {
        if (state.activeAudio === audio && !state.ttsMuted) {
          setSpeakingUi(true);
        }
      });
      audio.addEventListener("pause", () => {
        if (state.activeAudio === audio) {
          setSpeakingUi(false);
        }
      });
      audio.addEventListener("ended", cleanup, { once: true });
      audio.addEventListener(
        "error",
        () => {
          cleanup();
          speakWithBrowserFallback(hinglishText, hindiText);
        },
        { once: true }
      );

      await audio.play();
    } catch (err) {
      setSpeakingUi(false);
      window.clearTimeout(timeoutId);
      if (err && err.name === "AbortError" && state.ttsAbortController !== controller) {
        return;
      }
      await speakWithBrowserFallback(hinglishText, hindiText);
    }
  }

  function updateTtsButton() {
    if (state.ttsMuted) {
      el.ttsToggleIcon.textContent = "volume_off";
      el.ttsToggleLabel.textContent = "Muted";
      el.ttsToggleBtn.classList.add("text-amber-700", "bg-amber-50");
    } else {
      el.ttsToggleIcon.textContent = "volume_up";
      el.ttsToggleLabel.textContent = "Voice On";
      el.ttsToggleBtn.classList.remove("text-amber-700", "bg-amber-50");
    }
  }

  function setListeningUi(active) {
    state.isListening = active;
    el.micTrigger.setAttribute("data-listening", active ? "true" : "false");
    el.micTrigger.classList.toggle("is-listening", active);
    el.equalizer.classList.toggle("is-listening", active);

    if (active) {
      el.micIcon.textContent = "stop_circle";
      el.micLabel.textContent = "Listening… (Tap to Stop)";
      el.micSublabel.textContent =
        state.captureMode === "media"
          ? "Recording (Gemini Audio) • Tap Stop or release Spacebar"
          : `Active (${state.sttLang}) • Tap Stop or release Spacebar`;
    } else {
      el.micIcon.textContent = "mic";
      el.micLabel.textContent = "Tap to Speak";
      el.micSublabel.textContent = "Hold Spacebar or type Hinglish";
    }
  }

  function isEditableTarget(target) {
    if (!target || typeof target !== "object") return false;
    const tag = (target.tagName || "").toUpperCase();
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
    if (target.isContentEditable) return true;
    return typeof target.closest === "function" && Boolean(target.closest("[contenteditable]"));
  }

  function shouldUseGeminiAudioCapture() {
    return Boolean(
      state.keyConfigured &&
        typeof window.MediaRecorder !== "undefined" &&
        navigator.mediaDevices &&
        typeof navigator.mediaDevices.getUserMedia === "function"
    );
  }

  function clearSpaceStopTimer() {
    if (state.spaceStopTimer !== null) {
      window.clearTimeout(state.spaceStopTimer);
      state.spaceStopTimer = null;
    }
  }

  function stopMediaStreamTracks(stream) {
    if (!stream || typeof stream.getTracks !== "function") return;
    stream.getTracks().forEach((track) => {
      try {
        track.stop();
      } catch (_err) {
        // ignore track cleanup errors
      }
    });
  }

  function stopVoiceCapture(delayMs = 0) {
    clearSpaceStopTimer();
    const doStop = () => {
      if (state.recordingPendingStart) {
        state.captureCancelledBeforeStart = true;
      }
      if (state.mediaRecorder && state.mediaRecorder.state === "recording") {
        state.userStoppedManually = true;
        try {
          state.mediaRecorder.stop();
        } catch (_err) {
          stopMediaStreamTracks(state.mediaStream);
          state.mediaStream = null;
          state.mediaRecorder = null;
          state.captureMode = null;
          setListeningUi(false);
        }
        return;
      }
      if (state.recognition && state.isListening) {
        state.userStoppedManually = true;
        try {
          state.recognition.stop();
        } catch (_err) {
          state.captureMode = null;
          setListeningUi(false);
        }
      }
    };
    if (delayMs > 0) {
      state.spaceStopTimer = window.setTimeout(doStop, delayMs);
    } else {
      doStop();
    }
  }

  function pickSupportedAudioMimeType() {
    if (typeof window.MediaRecorder === "undefined" || typeof window.MediaRecorder.isTypeSupported !== "function") {
      return "";
    }
    const candidates = [
      "audio/webm;codecs=opus",
      "audio/webm",
      "audio/ogg;codecs=opus",
      "audio/mp4",
    ];
    return candidates.find((mime) => window.MediaRecorder.isTypeSupported(mime)) || "";
  }

  function inferProcessingProfile(transcript) {
    const low = String(transcript || "").trim().toLowerCase();
    if (!low) return "audio_auto";

    const hasOrderNumbers =
      /\b\d+(?:\.\d+)?\s*(?:kgs?|kilos?|kilograms?|l|ltr|litre|liter|litres|liters)\b/.test(low) ||
      /\b\d+\s*(?:dabba|dabbe|dabbon|dibba|dibbe|box|boxes|drum|drums|bag|bags|bora|bori|can|cans|carboy|carboys)\b/.test(low) ||
      /(?:rate|@|rs\.?|rupees|rupaye|price|bhav)\s*(?:of|is|ka|ke|:)?\s*\d+/.test(low) ||
      /\b\d+(?:\.\d+)?\s*(?:%|percent|pct)\s*discount\b|\bdiscount\s*\d+/.test(low);

    if (/(?:naya order|new order|fresh order|clear order|reset order|naya bill|new bill)/.test(low)) {
      return hasOrderNumbers ? "new_order" : "reset";
    }

    if (
      /(?:hata do|hatado|hatao|hata de|remove|delete|nikal do|nikaldo|nikalo|nahi chahiye|nhi chahiye|mat bhejo|cancel karo|drop|हटा दो|निकाल दो|नहीं चाहिए)/.test(
        low
      )
    ) {
      return "remove_item";
    }

    const hasActiveItems = Boolean(
      state.currentDraft && Array.isArray(state.currentDraft.items) && state.currentDraft.items.length > 0
    );

    if (!hasOrderNumbers && !/(?:nahi|nhi|cancel|badal|change|edit|discount|standard rate|default rate|नहीं|कैंसल)/.test(low)) {
      if (
        /(?:confirm|कन्फर्म|कंफर्म|finalize|finalise|final kar|order final|bill final|फाइनल|pakka|पक्का|lock kar|save kar|save bill|save invoice|bill save|invoice save|सेव कर|place order|order place)/.test(
          low
        )
      ) {
        return "confirm_order";
      }
      const cleanedAffirm = low.replace(/[,.!?।]+/g, " ").replace(/\s+/g, " ").trim();
      if (
        hasActiveItems &&
        /^(?:haan|ha|han|haan ji|ha ji|hanji|yes|yep|yeah|ok|okay|theek hai|thik hai|sahi hai|bilkul|bilkul sahi|done|done hai|proceed|perfect|haan theek hai|ha theek hai|haan sahi hai|हाँ|हां|जी हाँ|ठीक है|सही है|बिल्कुल)$/.test(
          cleanedAffirm
        )
      ) {
        return "confirm_order";
      }
    }

    if (!hasOrderNumbers) {
      if (
        /(?:party|parties|customer|customers|buyer|buyers|पार्टी|पार्टियां)/.test(low) &&
        /(?:kaun|kon|list|batao|dikhao|available|registered|kya|which|what|\?)/.test(low)
      ) {
        return "general_inquiry";
      }

      if (
        /^(?:hi|hey|hello|namaste|namaskar|नमस्ते|help|madad)[!.?\s]*$/.test(low) ||
        /(?:kya kar sakte|kaise use|kaise kaam|what can you do|how does this work|क्या कर सकते)/.test(low)
      ) {
        return "general_inquiry";
      }

      const hasRateWord = /(?:rate|price|bhav|daam|kitne ka|kitna ka|रेट|भाव|दाम)/.test(low);
      const hasCatalogueCue =
        /(?:catalogue|catalog|कैटलॉग|inventory|available|uplabdh|उपलब्ध|stock|kaun[- ]kaun|kon[- ]kon|kya[- ]kya|कौन[- ]कौन|क्या[- ]क्या|item list|items list|product list|chemical list|naam bata|name bata|नाम बता)/.test(
          low
        );

      if (hasCatalogueCue && !(hasRateWord && !/(?:available|uplabdh|उपलब्ध|catalogue|catalog|items|chemicals|products|naam|name)/.test(low))) {
        return "catalogue_inquiry";
      }

      if (
        hasRateWord &&
        /(?:kya hai|kitne|kitna|batao|bataiye|bata do|what is|how much|list|\?|क्या है|कितने|कितना|बताओ)/.test(low)
      ) {
        return "rate_inquiry";
      }
    }

    if (
      hasActiveItems &&
      /(?:kar do|kardo|update|change|set|badal|edit|laga do|lagado|standard rate|default rate|normal rate)/.test(low)
    ) {
      return "patch_draft";
    }

    return "new_order";
  }

  function clearProcessingTimers() {
    state.processingTimers.forEach((timerId) => window.clearTimeout(timerId));
    state.processingTimers = [];
  }

  function setProcessingStage(stageIndex, profileKey = state.activeProcessingProfile) {
    const profile = PROCESSING_PROFILES[profileKey] || PROCESSING_PROFILES.audio_auto;
    const stage = profile.stages[stageIndex] || profile.stages[0];
    if (el.processingIntentBadge) {
      el.processingIntentBadge.textContent = profile.badge;
    }
    if (el.processingStageTitle) {
      el.processingStageTitle.textContent = stage.title;
    }
    if (el.processingStageSub) {
      el.processingStageSub.textContent = stage.sub;
    }
    el.procDots.forEach((dot, idx) => {
      if (!dot) return;
      dot.classList.toggle("is-done", idx < stageIndex);
      dot.classList.toggle("is-active", idx === stageIndex);
    });
  }

  function startProcessingFeedback(profileKey = "audio_auto") {
    clearProcessingTimers();
    state.isProcessingOrder = true;
    state.processingRequestId += 1;
    const resolvedProfileKey = PROCESSING_PROFILES[profileKey] ? profileKey : "audio_auto";
    state.activeProcessingProfile = resolvedProfileKey;
    const profile = PROCESSING_PROFILES[resolvedProfileKey];
    const requestId = state.processingRequestId;

    if (el.micBtn) el.micBtn.disabled = true;
    if (el.voiceSubmitBtn) el.voiceSubmitBtn.disabled = true;
    if (el.trySampleBtn) el.trySampleBtn.disabled = true;
    if (el.micLabel && !state.isListening) {
      el.micLabel.textContent = "Processing…";
    }
    if (el.micSublabel && !state.isListening) {
      el.micSublabel.textContent = profile.micSub;
    }
    if (el.ambiguityPills) {
      el.ambiguityPills.querySelectorAll("button").forEach((btn) => {
        btn.disabled = true;
      });
    }

    if (el.processingStepper) {
      el.processingStepper.classList.remove("hidden");
      animateElement(el.processingStepper, "fade-slide-enter");
    }
    if (profile.shimmerCards) {
      if (el.invoiceCard) el.invoiceCard.classList.add("is-processing");
      if (el.stickersCard) el.stickersCard.classList.add("is-processing");
    } else {
      if (el.invoiceCard) el.invoiceCard.classList.remove("is-processing");
      if (el.stickersCard) el.stickersCard.classList.remove("is-processing");
    }

    setProcessingStage(0, resolvedProfileKey);
    profile.stages.slice(1).forEach((stage, offset) => {
      const timerId = window.setTimeout(() => {
        if (state.isProcessingOrder && state.processingRequestId === requestId) {
          setProcessingStage(offset + 1, resolvedProfileKey);
        }
      }, stage.delayMs);
      state.processingTimers.push(timerId);
    });

    return requestId;
  }

  function stopProcessingFeedback(requestId = null) {
    if (requestId !== null && requestId !== state.processingRequestId) {
      return;
    }
    clearProcessingTimers();
    state.isProcessingOrder = false;

    if (el.processingStepper) {
      el.processingStepper.classList.add("hidden");
    }
    if (el.invoiceCard) el.invoiceCard.classList.remove("is-processing");
    if (el.stickersCard) el.stickersCard.classList.remove("is-processing");

    if (el.micBtn) el.micBtn.disabled = false;
    if (el.voiceSubmitBtn) el.voiceSubmitBtn.disabled = false;
    if (el.trySampleBtn) el.trySampleBtn.disabled = false;
    if (el.ambiguityPills) {
      el.ambiguityPills.querySelectorAll("button").forEach((btn) => {
        btn.disabled = false;
      });
    }
    if (!state.isListening) {
      setListeningUi(false);
    }
  }

  async function processAudioBlob(blob) {
    if (state.isUploadingAudio || state.isProcessingOrder) return;
    if (!blob || blob.size === 0) {
      el.transcriptText.textContent = state.lastTranscript
        ? `“${state.lastTranscript}”`
        : DEFAULT_TRANSCRIPT_HINT;
      surfaceVoiceStatus("No audio captured. Hold Spacebar slightly longer while speaking.", true);
      return;
    }

    state.isUploadingAudio = true;
    const reqId = startProcessingFeedback("audio_auto");
    el.transcriptText.textContent = "Transcribing & understanding your voice with Gemini…";

    const mime = (blob.type || "audio/webm").toLowerCase();
    const ext = mime.includes("ogg") ? "ogg" : mime.includes("mp4") ? "m4a" : "webm";
    const formData = new FormData();
    formData.append("audio", blob, `order.${ext}`);
    const outboundDraft = getOutboundDraft();
    formData.append("current_draft", outboundDraft ? JSON.stringify(outboundDraft) : "null");

    try {
      const resp = await fetch("/api/voice/audio", {
        method: "POST",
        body: formData,
      });

      if (reqId !== state.processingRequestId) return;

      if (!resp.ok) {
        const errData = await resp.json().catch(() => ({}));
        const detail = errData.detail || `Audio processing failed (HTTP ${resp.status})`;
        if (resp.status === 503 && detail.toLowerCase().includes("not configured")) {
          updateEnginePill(false, "local_fallback");
        }
        el.transcriptText.textContent = state.lastTranscript
          ? `“${state.lastTranscript}”`
          : DEFAULT_TRANSCRIPT_HINT;
        showToast(detail, resp.status === 503 ? "amber" : "error");
        return;
      }

      const data = await resp.json();
      if (reqId !== state.processingRequestId) return;

      const recognized = (data.transcript || "").trim();
      if (recognized) {
        state.lastTranscript = recognized;
        el.transcriptText.textContent = `“${recognized}”`;
        animateElement(el.transcriptText, "fade-slide-enter");
        el.voiceTextInput.value = recognized;
      } else {
        el.transcriptText.textContent = state.lastTranscript
          ? `“${state.lastTranscript}”`
          : DEFAULT_TRANSCRIPT_HINT;
      }
      stopProcessingFeedback(reqId);
      applyVoiceResponse(data);
    } catch (err) {
      if (reqId !== state.processingRequestId) return;
      el.transcriptText.textContent = state.lastTranscript
        ? `“${state.lastTranscript}”`
        : DEFAULT_TRANSCRIPT_HINT;
      showToast(err.message || "Failed to send audio to Gemini.", "error");
    } finally {
      state.isUploadingAudio = false;
      stopProcessingFeedback(reqId);
    }
  }

  async function startMediaRecorderCapture() {
    clearSpaceStopTimer();
    stopCurrentTtsAudio();

    state.recordingPendingStart = true;
    state.captureCancelledBeforeStart = false;
    state.suppressSubmitOnStop = false;
    state.userStoppedManually = false;

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      state.recordingPendingStart = false;

      if (state.captureCancelledBeforeStart || state.suppressSubmitOnStop) {
        stopMediaStreamTracks(stream);
        state.captureCancelledBeforeStart = false;
        state.suppressSubmitOnStop = false;
        return;
      }

      const preferredMime = pickSupportedAudioMimeType();
      const recorder = preferredMime
        ? new window.MediaRecorder(stream, { mimeType: preferredMime })
        : new window.MediaRecorder(stream);

      state.mediaStream = stream;
      state.mediaRecorder = recorder;
      state.mediaChunks = [];
      state.captureMode = "media";

      recorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          state.mediaChunks.push(event.data);
        }
      };

      recorder.onerror = () => {
        stopMediaStreamTracks(stream);
        state.mediaStream = null;
        state.mediaRecorder = null;
        state.captureMode = null;
        setListeningUi(false);
        surfaceVoiceStatus("Audio recording failed. You can type your command below.", true);
      };

      recorder.onstop = () => {
        stopMediaStreamTracks(stream);
        state.mediaStream = null;
        state.mediaRecorder = null;
        state.captureMode = null;
        setListeningUi(false);

        if (state.suppressSubmitOnStop) {
          state.suppressSubmitOnStop = false;
          state.mediaChunks = [];
          return;
        }

        const finalMime = recorder.mimeType || preferredMime || "audio/webm";
        const blob = new Blob(state.mediaChunks, { type: finalMime });
        state.mediaChunks = [];
        processAudioBlob(blob);
      };

      recorder.start();
      setListeningUi(true);
      el.transcriptText.textContent = "Recording audio for Gemini AI… speak an order, edit, or ask about available items";
    } catch (err) {
      state.recordingPendingStart = false;
      state.captureCancelledBeforeStart = false;
      state.captureMode = null;
      setListeningUi(false);
      const errName = (err && err.name) || "";
      if (errName === "NotAllowedError" || errName === "PermissionDeniedError") {
        surfaceVoiceStatus(describeSpeechError("not-allowed"), true);
      } else if (errName === "NotFoundError" || errName === "DevicesNotFoundError") {
        surfaceVoiceStatus(describeSpeechError("audio-capture"), true);
      } else {
        surfaceVoiceStatus(
          `Could not start microphone (${err && err.message ? err.message : "unknown error"}).`,
          true
        );
      }
    }
  }

  function startVoiceCapture() {
    if (state.isProcessingOrder || state.isUploadingAudio) return;
    if (state.isListening || state.recordingPendingStart) {
      stopVoiceCapture(0);
      return;
    }

    if (shouldUseGeminiAudioCapture()) {
      startMediaRecorderCapture();
    } else {
      startSpeechRecognition(state.sttLang);
    }
  }

  function describeSpeechError(errorCode) {
    switch (errorCode) {
      case "not-allowed":
      case "service-not-allowed":
        return "Microphone permission denied. Allow mic access in Chrome site settings or type your Hinglish command below.";
      case "no-speech":
        return "No speech detected. Hold Spacebar slightly longer or speak closer to your microphone.";
      case "audio-capture":
        return "No working microphone found or mic is busy in another app. Use the text box below.";
      case "network":
        return "Browser speech recognition network error. Check connectivity or type your command below.";
      case "aborted":
        return "Voice listening stopped before capturing speech.";
      default:
        return `Voice capture error (${errorCode}). You can type your Hinglish command below.`;
    }
  }

  function startSpeechRecognition(lang = state.sttLang) {
    clearSpaceStopTimer();
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      surfaceVoiceStatus(
        "Web Speech API is not supported in this browser — type your Hinglish command in the input box below.",
        true
      );
      el.voiceTextInput.focus();
      return;
    }

    if (state.isListening && state.recognition) {
      stopVoiceCapture(0);
      return;
    }

    stopCurrentTtsAudio();

    const recognition = new SpeechRec();
    state.recognition = recognition;
    state.captureMode = "speech";
    state.finalTranscriptBuffer = "";
    state.lastInterimTranscript = "";
    state.recognitionErrorOccurred = false;
    state.userStoppedManually = false;
    state.suppressSubmitOnStop = false;

    recognition.lang = lang;
    recognition.interimResults = true;
    recognition.continuous = true;
    recognition.maxAlternatives = 1;

    let fallbackRetrying = false;

    recognition.onstart = () => {
      setListeningUi(true);
      if (!state.finalTranscriptBuffer && !state.lastInterimTranscript) {
        el.transcriptText.textContent = `Listening (${lang})… speak an order, edit, or ask about available items`;
      }
    };

    recognition.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const segment = event.results[i][0].transcript;
        if (event.results[i].isFinal) {
          state.finalTranscriptBuffer += segment + " ";
        } else {
          interim += segment;
        }
      }
      state.lastInterimTranscript = interim.trim();
      const preview = `${state.finalTranscriptBuffer}${interim}`.trim();
      if (preview) {
        el.transcriptText.textContent = `“${preview}”`;
        el.voiceTextInput.value = preview;
      }
    };

    recognition.onerror = (event) => {
      if (event.error === "language-not-supported" && lang === "hi-IN" && !fallbackRetrying) {
        fallbackRetrying = true;
        state.recognitionErrorOccurred = true;
        state.captureMode = null;
        setListeningUi(false);
        state.recognition = null;
        startSpeechRecognition("en-IN");
        return;
      }

      if (event.error === "aborted" && (state.userStoppedManually || state.suppressSubmitOnStop)) {
        return;
      }

      if (event.error === "no-speech" && state.spaceHeld && !state.userStoppedManually) {
        return;
      }

      state.recognitionErrorOccurred = true;
      state.captureMode = null;
      setListeningUi(false);
      surfaceVoiceStatus(describeSpeechError(event.error), true);
    };

    recognition.onend = () => {
      if (fallbackRetrying) {
        state.recognition = null;
        return;
      }

      if (state.suppressSubmitOnStop) {
        state.suppressSubmitOnStop = false;
        state.captureMode = null;
        state.recognition = null;
        setListeningUi(false);
        return;
      }

      // Continuous mode: if browser ended on a pause before explicit stop, keep accumulating.
      if (!state.userStoppedManually && !state.recognitionErrorOccurred && state.isListening) {
        if (state.lastInterimTranscript) {
          state.finalTranscriptBuffer += state.lastInterimTranscript + " ";
          state.lastInterimTranscript = "";
        }
        try {
          recognition.start();
          return;
        } catch (_restartErr) {
          // Fall through and submit whatever was captured so far.
        }
      }

      setListeningUi(false);
      state.recognition = null;
      state.captureMode = null;

      const finalText = state.finalTranscriptBuffer.trim();
      const fallbackInterim = !state.recognitionErrorOccurred
        ? state.lastInterimTranscript.trim()
        : "";
      const captured = [finalText, fallbackInterim].filter(Boolean).join(" ").trim();

      if (captured) {
        processTranscript(captured);
      } else {
        el.transcriptText.textContent = state.lastTranscript
          ? `“${state.lastTranscript}”`
          : DEFAULT_TRANSCRIPT_HINT;
        if (!state.recognitionErrorOccurred && !state.userStoppedManually) {
          surfaceVoiceStatus(
            "No speech captured. Tap the mic or hold Spacebar while speaking.",
            true
          );
        }
      }
    };

    try {
      recognition.start();
    } catch (err) {
      state.captureMode = null;
      setListeningUi(false);
      state.recognition = null;
      surfaceVoiceStatus(
        `Could not start microphone (${err && err.message ? err.message : "unknown error"}).`,
        true
      );
    }
  }

  async function processTranscript(transcript) {
    const trimmed = (transcript || "").trim();
    if (!trimmed || state.isProcessingOrder || state.isUploadingAudio) return;

    state.lastTranscript = trimmed;
    el.transcriptText.textContent = `“${trimmed}”`;
    animateElement(el.transcriptText, "fade-slide-enter");
    el.voiceTextInput.value = trimmed;

    const reqId = startProcessingFeedback(inferProcessingProfile(trimmed));
    try {
      const resp = await fetch("/api/voice/process", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          transcript: trimmed,
          current_draft: getOutboundDraft(),
        }),
      });

      if (reqId !== state.processingRequestId) return;

      if (!resp.ok) {
        const errData = await resp.json().catch(() => ({}));
        throw new Error(errData.detail || `Server error (${resp.status})`);
      }

      const data = await resp.json();
      if (reqId !== state.processingRequestId) return;

      stopProcessingFeedback(reqId);
      applyVoiceResponse(data);
    } catch (err) {
      if (reqId !== state.processingRequestId) return;
      showToast(err.message || "Failed to process voice command.", "error");
    } finally {
      stopProcessingFeedback(reqId);
    }
  }

  function applyVoiceResponse(data) {
    const isReadOnlyInquiry =
      data.intent === "catalogue_inquiry" ||
      data.intent === "rate_inquiry" ||
      data.intent === "general_inquiry";
    const returnedEmptyDraft =
      data.invoice &&
      (!Array.isArray(data.invoice.items) || data.invoice.items.length === 0) &&
      !data.invoice.party;

    if (isReadOnlyInquiry && !state.currentDraft && returnedEmptyDraft) {
      state.currentDraft = null;
      state.stickers = [];
    } else if (data.intent === "reset" && returnedEmptyDraft) {
      state.currentDraft = null;
      state.stickers = [];
    } else {
      state.currentDraft = data.invoice;
      state.stickers = Array.isArray(data.stickers) ? data.stickers : [];
    }

    state.stickerIndex = 0;
    state.stickerSlideDir = "next";
    state.changedFields = Array.isArray(data.changed_fields) ? data.changed_fields : [];
    state.missingFields = Array.isArray(data.missing_fields) ? data.missing_fields : [];
    state.ambiguities = Array.isArray(data.ambiguities) ? data.ambiguities : [];
    state.spokenReply = data.spoken_reply || "";
    state.spokenReplyHi = data.spoken_reply_hi || "";
    state.lastIntent = data.intent || null;
    state.thinkingSteps = Array.isArray(data.thinking_steps) ? data.thinking_steps : [];

    if (data.intent === "confirm_order" && data.order_confirmed) {
      state.orderConfirmed = true;
      fetchHistoryCount();
      if (state.historyDrawerOpen) {
        fetchHistoryList();
      }
      const invNo = (data.invoice && data.invoice.invoice_number) || "Invoice";
      showToast(`Order confirmed & saved to History (#${invNo}). Ready to download PDFs!`, "success");
    } else if (
      data.intent === "new_order" ||
      data.intent === "patch_draft" ||
      data.intent === "remove_item" ||
      data.intent === "reset"
    ) {
      state.orderConfirmed = false;
    }

    if (data.engine_mode) {
      updateEnginePill(state.keyConfigured, data.engine_mode);
    }
    if (data.fallback_reason) {
      showToast(`Gemini fallback active: ${data.fallback_reason}`, "amber");
    }

    renderAll();
    speakReply(state.spokenReply, state.spokenReplyHi);
  }

  function getOutboundDraft() {
    if (state.currentDraft) return state.currentDraft;
    if (state.nextInvoiceNumber) {
      return { invoice_number: state.nextInvoiceNumber, items: [] };
    }
    return null;
  }

  function syncDerivedDraftWarnings(draft) {
    state.missingFields = [];
    state.ambiguities = [];
    (draft?.items || []).forEach((item, idx) => {
      if (item.rate === null || item.rate === undefined || Number(item.rate) <= 0) {
        state.missingFields.push(`items[${idx}].rate`);
      }
      if (item.is_ambiguous && Array.isArray(item.candidates) && item.candidates.length > 0) {
        state.ambiguities.push({
          field: `items[${idx}].product_name`,
          selected: item.product_name,
          candidates: item.candidates,
          message: `Did you mean ${item.candidates.join(" or ")}?`,
        });
      }
    });
  }

  async function recalculateDraft(updatedDraft, changedFieldHint = null) {
    try {
      const resp = await fetch("/api/invoice/recalculate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ invoice_draft: updatedDraft }),
      });

      if (!resp.ok) {
        const errData = await resp.json().catch(() => ({}));
        throw new Error(errData.detail || "Recalculation failed");
      }

      const data = await resp.json();
      state.currentDraft = data.invoice;
      state.stickers = Array.isArray(data.stickers) ? data.stickers : [];
      if (state.stickerIndex >= state.stickers.length) {
        state.stickerIndex = Math.max(0, state.stickers.length - 1);
      }

      state.changedFields = changedFieldHint ? [changedFieldHint] : [];
      syncDerivedDraftWarnings(state.currentDraft);
      if (state.currentDraft.items && state.currentDraft.items.length > 0) {
        state.spokenReply =
          changedFieldHint === "items.removed"
            ? `Item hata diya hai. Naya grand total ${formatINR(state.currentDraft.grand_total)} hai.`
            : `Updated. Naya grand total ${formatINR(state.currentDraft.grand_total)} hai.`;
      } else if (changedFieldHint === "items.removed") {
        state.spokenReply = "Item hata diya hai. Ab bill mein koi item nahi hai.";
      }

      state.lastIntent = changedFieldHint === "items.removed" ? "remove_item" : "patch_draft";
      state.thinkingSteps = [];
      state.orderConfirmed = false;
      renderAll();
    } catch (err) {
      showToast(err.message || "Could not recalculate invoice.", "error");
    }
  }

  function startInlineEdit(cellEl, initialValue, { step = "1", min = "0", max = null }, onCommit) {
    if (cellEl.querySelector("input")) return;

    const input = document.createElement("input");
    input.type = "number";
    input.name = "inline-edit-value";
    input.setAttribute("aria-label", "Edit value");
    input.step = step;
    input.min = min;
    if (max !== null) input.max = max;
    input.value = initialValue ?? "";
    input.className =
      "w-20 px-2 py-1 text-body-sm font-mono font-semibold text-on-surface bg-surface-container-lowest border border-primary rounded-md outline-none ring-2 ring-primary-container/30";

    const originalHtml = cellEl.innerHTML;
    cellEl.innerHTML = "";
    cellEl.appendChild(input);
    input.focus();
    input.select();

    let finished = false;
    const finish = (commit) => {
      if (finished) return;
      finished = true;
      if (!commit) {
        cellEl.innerHTML = originalHtml;
        return;
      }
      const parsed = Number(input.value);
      if (!Number.isFinite(parsed) || parsed < Number(min)) {
        cellEl.innerHTML = originalHtml;
        return;
      }
      onCommit(parsed);
    };

    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        finish(true);
      } else if (e.key === "Escape") {
        e.preventDefault();
        finish(false);
      }
    });
    input.addEventListener("blur", () => finish(true));
  }

  function renderAiReplyAndAmbiguities() {
    if (state.spokenReply) {
      el.aiReplyText.innerHTML = `<strong class="font-semibold text-primary">Awaaz ChemAI:</strong> ${escapeHtml(
        state.spokenReply
      )}`;
    } else {
      el.aiReplyText.innerHTML = `<strong class="font-semibold text-primary">Awaaz ChemAI:</strong> Ready for your Hinglish order or catalogue question. Tap the mic, hold Spacebar, type below, or click <em>Try Sample</em>.`;
    }

    if (el.aiThinkingTrace && el.aiThinkingStepsList) {
      if (Array.isArray(state.thinkingSteps) && state.thinkingSteps.length > 0) {
        const meta = INTENT_META[state.lastIntent] || INTENT_META.new_order;
        if (el.aiIntentPill) {
          el.aiIntentPill.textContent = meta.label;
          el.aiIntentPill.className = `inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-label-sm font-semibold ${meta.pillClass}`;
        }
        el.aiThinkingStepsList.innerHTML = state.thinkingSteps
          .map((step) => {
            const colonIdx = String(step).indexOf(":");
            if (colonIdx > 0 && colonIdx <= 12) {
              const prefix = String(step).slice(0, colonIdx);
              const body = String(step).slice(colonIdx + 1).trim();
              return `<li class="thinking-step-item flex items-start gap-2"><span class="thinking-step-tag shrink-0 font-label-sm text-[11px] font-semibold text-primary">${escapeHtml(
                prefix
              )}</span><span class="text-on-surface-variant">${escapeHtml(body)}</span></li>`;
            }
            return `<li class="thinking-step-item flex items-start gap-2"><span class="text-on-surface-variant">${escapeHtml(
              step
            )}</span></li>`;
          })
          .join("");
        el.aiThinkingTrace.classList.remove("hidden");
      } else {
        el.aiThinkingStepsList.innerHTML = "";
        el.aiThinkingTrace.classList.add("hidden");
      }
    }

    animateElement(el.aiReplyBanner, "fade-slide-enter");

    el.ambiguityPills.innerHTML = "";
    if (state.ambiguities.length > 0 && state.ambiguities[0].candidates) {
      el.ambiguityBar.classList.remove("hidden");
      state.ambiguities[0].candidates.forEach((candidate, idx) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className =
          "interactive-btn px-3 py-1 rounded-full bg-amber-100 hover:bg-amber-200 border border-amber-400 text-amber-950 font-label-sm text-label-sm font-semibold shadow-sm";
        btn.textContent = `${idx + 1}: ${candidate}`;
        btn.addEventListener("click", () => {
          processTranscript(`${candidate} kar do`);
        });
        el.ambiguityPills.appendChild(btn);
      });
    } else {
      el.ambiguityBar.classList.add("hidden");
    }

    if (el.confirmedActionsBar) {
      const showConfirmedBar = Boolean(
        state.orderConfirmed &&
          state.currentDraft &&
          Array.isArray(state.currentDraft.items) &&
          state.currentDraft.items.length > 0 &&
          state.missingFields.length === 0 &&
          state.ambiguities.length === 0
      );
      el.confirmedActionsBar.classList.toggle("hidden", !showConfirmedBar);
    }
  }

  function renderInvoice() {
    const draft = state.currentDraft;

    if (!draft) {
      el.invoiceStatusBadge.textContent = "Empty Draft";
      el.invoiceStatusBadge.className =
        "px-2.5 py-0.5 rounded-full bg-surface-container-low text-tertiary text-label-sm font-label-sm";
      el.gstModeBadge.textContent = "CGST + SGST (Intra-State)";
      el.invoiceNumber.textContent = `#${state.nextInvoiceNumber || "INV-2026-001"}`;
      el.invoiceDate.textContent = `Date: ${new Date().toISOString().slice(0, 10)}`;

      el.partyName.textContent = "No party selected yet";
      el.partyAddress.textContent =
        "Speak or select a B2B buyer (e.g. Sharma RO Plant, Apex Utilities Noida)";
      el.partyGstin.textContent = "—";
      el.partyState.textContent = "State Code: —";

      el.itemsTbody.innerHTML = `
        <tr>
          <td colspan="7" class="py-10 px-4 text-center text-body-sm text-tertiary">
            No chemical items in draft yet. Tap the mic, type a Hinglish command, or click <strong>Try Sample</strong>.
          </td>
        </tr>
      `;

      el.subtotalVal.textContent = "₹0.00";
      el.discountTrigger.textContent = "0%";
      el.discountAmountVal.textContent = "-₹0.00";
      el.taxableVal.textContent = "₹0.00";
      el.gstRows.innerHTML = `
        <div class="flex justify-between items-center text-body-sm font-body-sm text-tertiary">
          <span>CGST (9%):</span>
          <span class="font-medium font-mono text-on-surface">₹0.00</span>
        </div>
        <div class="flex justify-between items-center text-body-sm font-body-sm text-tertiary">
          <span>SGST (9%):</span>
          <span class="font-medium font-mono text-on-surface">₹0.00</span>
        </div>
      `;
      el.grandTotalVal.textContent = "₹0.00";
      el.exportGuardHint.classList.add("hidden");
      return;
    }

    const items = Array.isArray(draft.items) ? draft.items : [];
    const hasMissingRate = items.some((it) => it.rate === null || it.rate === undefined || Number(it.rate) <= 0);

    if (items.length > 0 && state.orderConfirmed && !hasMissingRate) {
      el.invoiceStatusBadge.textContent = "Confirmed & Saved";
      el.invoiceStatusBadge.className =
        "px-2.5 py-0.5 rounded-full bg-primary text-on-primary text-label-sm font-label-sm font-semibold";
    } else {
      el.invoiceStatusBadge.textContent = items.length > 0 ? "Draft via Voice" : "Empty Draft";
      el.invoiceStatusBadge.className =
        items.length > 0
          ? "px-2.5 py-0.5 rounded-full bg-secondary-fixed text-on-secondary-fixed text-label-sm font-label-sm"
          : "px-2.5 py-0.5 rounded-full bg-surface-container-low text-tertiary text-label-sm font-label-sm";
    }

    if (draft.gst_mode === "IGST") {
      el.gstModeBadge.textContent = "IGST 18% (Inter-State)";
      el.gstModeBadge.className =
        "px-2.5 py-0.5 rounded-full bg-indigo-50 border border-indigo-200 text-indigo-800 text-label-sm font-label-sm font-semibold";
    } else {
      el.gstModeBadge.textContent = "CGST + SGST (Intra-State)";
      el.gstModeBadge.className =
        "px-2.5 py-0.5 rounded-full bg-surface-container-high text-on-primary-container text-label-sm font-label-sm font-semibold";
    }

    el.invoiceNumber.textContent = `#${draft.invoice_number || "INV-2026-001"}`;
    el.invoiceDate.textContent = `Date: ${draft.invoice_date || "—"}`;

    if (draft.party) {
      el.partyName.textContent = draft.party.city
        ? `${draft.party.name}, ${draft.party.city}`
        : draft.party.name;
      el.partyAddress.textContent = draft.party.address || "Custom party (details pending)";
      el.partyGstin.textContent = draft.party.gstin || "Unregistered / Pending";
      el.partyState.textContent = draft.party.state_code
        ? `State Code: ${draft.party.state_code}${draft.party.state ? ` (${draft.party.state})` : ""}`
        : "State Code: — (Inter-State IGST)";
    } else {
      el.partyName.textContent = "Walk-in / Unassigned Party";
      el.partyAddress.textContent = "Mention party name in Hinglish to auto-fill GSTIN & state";
      el.partyGstin.textContent = "—";
      el.partyState.textContent = "State Code: — (Defaults to IGST)";
    }

    if (state.changedFields.includes("party")) {
      animateElement(el.partyCard, "cell-flash");
    }

    // Render chemical items table
    if (items.length === 0) {
      el.itemsTbody.innerHTML = `
        <tr>
          <td colspan="7" class="py-10 px-4 text-center text-body-sm text-tertiary">
            No items parsed yet. Try dictating quantity, chemical name, and rate.
          </td>
        </tr>
      `;
    } else {
      el.itemsTbody.innerHTML = "";
      items.forEach((item, idx) => {
        const row = document.createElement("tr");
        row.className = "group hover:bg-surface-container-low/30 transition-colors";

        const isRowChanged = state.changedFields.includes(`items[${idx}]`);
        const isNameChanged = isRowChanged || state.changedFields.includes(`items[${idx}].product_name`);
        const isQtyChanged = isRowChanged || state.changedFields.includes(`items[${idx}].quantity`);
        const isRateChanged = isRowChanged || state.changedFields.includes(`items[${idx}].rate`);

        const isRateMissing =
          item.rate === null ||
          item.rate === undefined ||
          Number(item.rate) <= 0 ||
          state.missingFields.includes(`items[${idx}].rate`);

        const packNum = Number(item.pack_size || 25);
        const containerLabel = pluralizeContainer(item.container_type, Number(item.quantity));
        const totalQtyNum = Number(item.total_quantity || Number(item.quantity) * packNum);
        const formattedRate = formatRate(item.rate);

        // Description cell
        const descTd = document.createElement("td");
        descTd.className = `py-4 px-4 ${isNameChanged ? "cell-flash" : ""}`;
        descTd.innerHTML = `
          <div class="font-label-md text-label-md font-semibold text-on-surface flex flex-wrap items-center gap-1.5">
            <span>${escapeHtml(item.product_name)} (${escapeHtml(packNum)} ${escapeHtml(item.unit)} ${escapeHtml(
              item.container_type
            )})</span>
            ${
              item.is_ambiguous
                ? '<span class="inline-flex items-center px-2 py-0.5 rounded-full bg-amber-100 border border-amber-300 text-amber-900 text-[11px] font-semibold">Confirm variant</span>'
                : ""
            }
          </div>
        `;

        // HSN cell
        const hsnTd = document.createElement("td");
        hsnTd.className = "py-4 px-3 font-mono font-body-sm text-body-sm text-on-surface-variant";
        hsnTd.textContent = item.hsn_code || "—";

        // Quantity cell (inline tap-to-edit)
        const qtyTd = document.createElement("td");
        qtyTd.className = `py-4 px-3 ${isQtyChanged ? "cell-flash" : ""}`;
        const qtyBtn = document.createElement("div");
        qtyBtn.className = "editable-cell inline-block px-2 py-1 font-label-md text-label-md font-medium text-on-surface";
        qtyBtn.title = "Tap to edit quantity";
        qtyBtn.textContent = `${item.quantity} ${containerLabel} (${totalQtyNum} ${item.unit})`;
        qtyBtn.addEventListener("click", () => {
          startInlineEdit(qtyBtn, item.quantity, { step: "1", min: "1" }, (newQty) => {
            const cloned = structuredClone(state.currentDraft);
            cloned.items[idx].quantity = Math.round(newQty);
            recalculateDraft(cloned, `items[${idx}].quantity`);
          });
        });
        qtyTd.appendChild(qtyBtn);

        // Rate cell (inline tap-to-edit + missing highlight)
        const rateTd = document.createElement("td");
        rateTd.className = `py-4 px-3 font-label-md text-label-md ${
          isRateMissing ? "cell-missing" : isRateChanged ? "cell-flash" : ""
        }`;
        const rateBtn = document.createElement("div");
        rateBtn.className = "editable-cell inline-flex items-center gap-1.5 px-2 py-1";
        rateBtn.title = "Tap to edit unit rate";
        if (isRateMissing) {
          rateBtn.innerHTML = `<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-100 border border-amber-400 text-amber-950 text-[11px] font-semibold">Tap or speak rate</span>`;
        } else {
          rateBtn.innerHTML = `<span class="font-medium text-on-surface">${escapeHtml(formattedRate)}/${escapeHtml(
            item.unit
          )}</span>`;
        }
        rateBtn.addEventListener("click", () => {
          startInlineEdit(
            rateBtn,
            item.rate && Number(item.rate) > 0 ? item.rate : "",
            { step: "0.01", min: "0.01" },
            (newRate) => {
              const cloned = structuredClone(state.currentDraft);
              cloned.items[idx].rate = newRate;
              recalculateDraft(cloned, `items[${idx}].rate`);
            }
          );
        });
        rateTd.appendChild(rateBtn);

        // GST cell
        const gstTd = document.createElement("td");
        gstTd.className = "py-4 px-3";
        gstTd.innerHTML = `<span class="inline-flex items-center px-2 py-0.5 rounded bg-surface-container text-on-tertiary-container font-label-sm text-label-sm font-semibold">${escapeHtml(
          item.gst_rate ?? 18
        )}%</span>`;

        // Total cell
        const totalTd = document.createElement("td");
        totalTd.className = `py-4 px-4 text-right font-label-md text-label-md font-semibold text-on-surface font-mono ${
          isQtyChanged || isRateChanged ? "cell-flash" : ""
        }`;
        totalTd.textContent = formatINR(item.line_total);

        // Subtle row remove button cell
        const removeTd = document.createElement("td");
        removeTd.className = "py-4 pl-1 pr-3 text-right";
        const removeBtn = document.createElement("button");
        removeBtn.type = "button";
        removeBtn.className =
          "invoice-row-remove-btn inline-flex items-center justify-center w-7 h-7 rounded-md text-tertiary/60 hover:text-error hover:bg-error-container/30 transition-colors text-base leading-none font-semibold";
        removeBtn.setAttribute("aria-label", `Remove ${item.product_name}`);
        removeBtn.title = `Remove ${item.product_name}`;
        removeBtn.textContent = "×";
        removeBtn.addEventListener("click", () => {
          const cloned = structuredClone(state.currentDraft);
          cloned.items.splice(idx, 1);
          recalculateDraft(cloned, "items.removed");
        });
        removeTd.appendChild(removeBtn);

        row.append(descTd, hsnTd, qtyTd, rateTd, gstTd, totalTd, removeTd);
        el.itemsTbody.appendChild(row);
      });
    }

    // Breakdown totals
    el.subtotalVal.textContent = formatINR(draft.subtotal);
    const discPct = Number(draft.discount_percent || 0);
    el.discountTrigger.textContent = `${Number.isInteger(discPct) ? discPct : discPct.toFixed(1)}%`;
    el.discountAmountVal.textContent = `-${formatINR(draft.discount_amount)}`;
    if (state.changedFields.includes("discount_percent")) {
      animateElement(el.discountRow, "cell-flash");
    }
    el.taxableVal.textContent = formatINR(draft.taxable_amount);

    if (draft.gst_mode === "IGST") {
      el.gstRows.innerHTML = `
        <div class="flex justify-between items-center text-body-sm font-body-sm text-tertiary">
          <span>IGST (${escapeHtml(draft.igst_rate ?? 18)}%):</span>
          <span class="font-medium font-mono text-on-surface">${formatINR(draft.igst_amount)}</span>
        </div>
      `;
    } else {
      el.gstRows.innerHTML = `
        <div class="flex justify-between items-center text-body-sm font-body-sm text-tertiary">
          <span>CGST (${escapeHtml(draft.cgst_rate ?? 9)}%):</span>
          <span class="font-medium font-mono text-on-surface">${formatINR(draft.cgst_amount)}</span>
        </div>
        <div class="flex justify-between items-center text-body-sm font-body-sm text-tertiary">
          <span>SGST (${escapeHtml(draft.sgst_rate ?? 9)}%):</span>
          <span class="font-medium font-mono text-on-surface">${formatINR(draft.sgst_amount)}</span>
        </div>
      `;
    }

    el.grandTotalVal.textContent = formatINR(draft.grand_total);
    if (state.changedFields.length > 0) {
      animateElement(el.grandTotalVal, "cell-flash");
    }

    if (items.length === 0 || hasMissingRate) {
      el.exportGuardHint.classList.remove("hidden");
      el.exportGuardHintText.textContent =
        items.length === 0 ? "Add at least one item for PDF export" : "Missing rate — tap or speak rate before PDF export";
    } else {
      el.exportGuardHint.classList.add("hidden");
    }
  }

  function renderBarcodeSvg(code) {
    const text = String(code || "AWAAZ-CHEMAI");
    const rects = [];
    let x = 0;
    for (let i = 0; i < text.length; i += 1) {
      const charCode = text.charCodeAt(i);
      const w1 = (charCode % 3) + 1;
      const gap = ((charCode >> 2) % 2) + 1.5;
      const w2 = ((charCode >> 4) % 3) + 1;
      rects.push(`<rect x="${x}" y="0" width="${w1}" height="36"></rect>`);
      x += w1 + gap;
      rects.push(`<rect x="${x}" y="0" width="${w2}" height="36"></rect>`);
      x += w2 + 2;
      if (x > 174) break;
    }
    el.stickerBarcodeSvg.setAttribute("viewBox", `0 0 ${Math.max(120, Math.ceil(x))} 36`);
    el.stickerBarcodeSvg.innerHTML = rects.join("");
  }

  function renderStickers() {
    const total = state.stickers.length;
    el.stickerCountBadge.textContent = `${total} ${total === 1 ? "Label" : "Labels"} Ready`;
    el.downloadStickersLabel.textContent =
      total > 0 ? `Download ${total} Stickers PDF` : "Download Stickers PDF";

    if (total === 0) {
      el.stickerCounter.textContent = "No stickers yet";
      el.stickerPrevBtn.disabled = true;
      el.stickerNextBtn.disabled = true;
      el.stickerEmptyState.classList.remove("hidden");
      el.stickerPreviewCard.classList.add("hidden");
      el.stickerSummaryPill.textContent = "Ready for A4 2-column thermal/laser label sheet";
      return;
    }

    const idx = Math.max(0, Math.min(state.stickerIndex, total - 1));
    state.stickerIndex = idx;
    const sticker = state.stickers[idx];

    el.stickerCounter.textContent = `Sticker ${idx + 1} of ${total}`;
    el.stickerPrevBtn.disabled = total <= 1;
    el.stickerNextBtn.disabled = total <= 1;

    el.stickerEmptyState.classList.add("hidden");
    el.stickerPreviewCard.classList.remove("hidden");

    el.stickerUnitHeading.textContent = `${sticker.unit_badge} — ${sticker.product_name.toUpperCase()} (${sticker.pack_display.toUpperCase()})`;
    el.stickerPartyName.textContent = sticker.party_name || "Walk-in / Unassigned Party";
    el.stickerDate.textContent = (state.currentDraft && state.currentDraft.invoice_date) || "—";
    el.stickerHsn.textContent = `${sticker.invoice_number || "INV"} • ${sticker.hsn_code || "HSN"}`;
    el.stickerBarcodeText.textContent = sticker.barcode_value;
    renderBarcodeSvg(sticker.barcode_value);

    const animClass = state.stickerSlideDir === "prev" ? "sticker-slide-prev" : "sticker-slide-next";
    el.stickerPreviewCard.classList.remove("sticker-slide-prev", "sticker-slide-next");
    void el.stickerPreviewCard.offsetWidth;
    el.stickerPreviewCard.classList.add(animClass);

    const remaining = total - 1;
    el.stickerSummaryPill.textContent =
      remaining > 0
        ? `Showing label ${idx + 1} of ${total} in A4 dispatch sheet`
        : "1 dispatch label ready for A4 sheet";
  }

  function renderAll() {
    renderAiReplyAndAmbiguities();
    renderInvoice();
    renderStickers();
  }

  async function downloadPdfForDraft(draft, endpoint, defaultPrefix) {
    if (!draft) {
      showToast("No active invoice draft yet. Speak, type an order, or click Try Sample first.", "amber");
      return false;
    }

    try {
      const resp = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ invoice_draft: draft }),
      });

      if (!resp.ok) {
        let detail = `Export blocked (HTTP ${resp.status})`;
        try {
          const errJson = await resp.json();
          if (errJson && errJson.detail) detail = errJson.detail;
        } catch (_parseErr) {
          // keep fallback detail
        }
        showToast(detail, resp.status === 400 ? "amber" : "error");
        return false;
      }

      const blob = await resp.blob();
      let filename = `${defaultPrefix}-${draft.invoice_number || "draft"}.pdf`;
      const disposition = resp.headers.get("Content-Disposition") || "";
      const match = disposition.match(/filename="?([^"]+)"?/i);
      if (match && match[1]) {
        filename = match[1];
      }

      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => window.URL.revokeObjectURL(url), 1000);
      return true;
    } catch (err) {
      showToast(err.message || "PDF download failed.", "error");
      return false;
    }
  }

  async function downloadPdf(endpoint, defaultPrefix) {
    const ok = await downloadPdfForDraft(state.currentDraft, endpoint, defaultPrefix);
    if (ok) {
      await fetchHistoryCount();
      if (state.historyDrawerOpen) {
        await fetchHistoryList();
      }
    }
  }

  function updateHistoryBadge(count) {
    const numeric = Math.max(0, Number(count) || 0);
    state.historyTotalCount = numeric;
    if (el.historyCount) {
      el.historyCount.textContent = String(numeric);
    }
    if (el.historyDrawerBadge) {
      el.historyDrawerBadge.textContent = `${numeric} saved`;
    }
  }

  async function fetchHistoryCount() {
    try {
      const resp = await fetch("/api/invoices");
      if (!resp.ok) return;
      const data = await resp.json();
      updateHistoryBadge(data.count ?? (Array.isArray(data.invoices) ? data.invoices.length : 0));
    } catch (_err) {
      // ignore transient history count fetch failures
    }
  }

  async function fetchNextInvoiceNumber() {
    try {
      const resp = await fetch("/api/invoices/next-number");
      if (!resp.ok) return;
      const data = await resp.json();
      if (data && data.invoice_number) {
        state.nextInvoiceNumber = data.invoice_number;
        if (!state.currentDraft && el.invoiceNumber) {
          el.invoiceNumber.textContent = `#${state.nextInvoiceNumber}`;
        }
      }
    } catch (_err) {
      // keep existing fallback number
    }
  }

  async function saveCurrentDraftToHistory() {
    const draft = state.currentDraft;
    if (!draft || !Array.isArray(draft.items) || draft.items.length === 0) return;

    try {
      const resp = await fetch("/api/invoices/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ invoice_draft: draft }),
      });
      if (!resp.ok) return;
      await fetchHistoryCount();
      if (state.historyDrawerOpen) {
        await fetchHistoryList();
      }
    } catch (_err) {
      // silent auto-save failure should not disrupt WhatsApp share
    }
  }

  function hasActiveHistoryFilters() {
    return Boolean(
      (el.historySearchInput && el.historySearchInput.value.trim()) ||
        (el.historyDateFrom && el.historyDateFrom.value) ||
        (el.historyDateTo && el.historyDateTo.value)
    );
  }

  function renderHistoryList(items) {
    if (!el.historyList || !el.historyEmptyState) return;
    el.historyList.innerHTML = "";

    if (!Array.isArray(items) || items.length === 0) {
      el.historyEmptyState.classList.remove("hidden");
      return;
    }

    el.historyEmptyState.classList.add("hidden");
    items.forEach((item) => {
      const card = document.createElement("div");
      card.className =
        "history-card rounded-xl border border-outline-variant/60 bg-surface-container-lowest p-3.5 shadow-sm hover:border-primary/40 transition-colors";
      card.setAttribute("data-invoice-number", item.invoice_number);

      const gstBadgeClass =
        item.gst_mode === "IGST"
          ? "bg-indigo-50 border border-indigo-200 text-indigo-800"
          : "bg-surface-container-high text-on-primary-container";
      const gstLabel = item.gst_mode === "IGST" ? "IGST" : "CGST+SGST";
      const itemLabel = `${item.item_count} ${item.item_count === 1 ? "item" : "items"}`;
      const stickerLabel = `${item.sticker_count} ${item.sticker_count === 1 ? "sticker" : "stickers"}`;

      card.innerHTML = `
        <div class="flex items-start justify-between gap-2">
          <div class="flex items-center gap-2 min-w-0 flex-wrap">
            <span class="font-mono text-label-sm font-bold text-primary">#${escapeHtml(item.invoice_number)}</span>
            <span class="px-2 py-0.5 rounded-full text-[10px] font-semibold ${gstBadgeClass}">${gstLabel}</span>
          </div>
          <button type="button" class="history-delete-btn w-6 h-6 rounded-md flex items-center justify-center text-tertiary/70 hover:text-error hover:bg-error-container/30 transition-colors text-base leading-none font-semibold" title="Delete ${escapeHtml(
            item.invoice_number
          )}" aria-label="Delete ${escapeHtml(item.invoice_number)}">×</button>
        </div>
        <div class="mt-1.5 font-label-md text-label-md font-semibold text-on-surface truncate">${escapeHtml(
          item.party_name
        )}</div>
        <div class="mt-1 flex items-center gap-2 text-[12px] text-tertiary">
          <span>${escapeHtml(item.invoice_date)}</span>
          <span>•</span>
          <span>${escapeHtml(itemLabel)}</span>
          <span>•</span>
          <span>${escapeHtml(stickerLabel)}</span>
        </div>
        <div class="mt-3 pt-2.5 border-t border-surface-container-low flex items-center justify-between gap-2">
          <span class="font-mono text-title-md font-bold text-on-surface">${escapeHtml(
            formatINR(item.grand_total)
          )}</span>
          <div class="flex items-center gap-1.5 shrink-0">
            <button type="button" class="history-load-btn interactive-btn px-2.5 py-1 rounded-lg bg-secondary-fixed/60 hover:bg-secondary-fixed text-on-secondary-fixed font-label-sm text-[12px] font-semibold">Load</button>
            <button type="button" class="history-pdf-btn interactive-btn px-2.5 py-1 rounded-lg bg-inverse-surface hover:bg-on-surface text-on-primary font-label-sm text-[12px] font-semibold">PDF</button>
          </div>
        </div>
      `;

      card.querySelector(".history-load-btn").addEventListener("click", () => {
        loadInvoiceFromHistory(item.invoice_number);
      });
      card.querySelector(".history-pdf-btn").addEventListener("click", () => {
        downloadHistoryInvoicePdf(item.invoice_number);
      });
      card.querySelector(".history-delete-btn").addEventListener("click", () => {
        deleteHistoryInvoice(item.invoice_number);
      });

      el.historyList.appendChild(card);
    });
  }

  async function fetchHistoryList() {
    if (el.historyLoading) el.historyLoading.classList.remove("hidden");
    try {
      const params = new URLSearchParams();
      const q = el.historySearchInput ? el.historySearchInput.value.trim() : "";
      const dateFrom = el.historyDateFrom ? el.historyDateFrom.value : "";
      const dateTo = el.historyDateTo ? el.historyDateTo.value : "";
      if (q) params.set("q", q);
      if (dateFrom) params.set("date_from", dateFrom);
      if (dateTo) params.set("date_to", dateTo);

      const query = params.toString();
      const resp = await fetch(query ? `/api/invoices?${query}` : "/api/invoices");
      if (!resp.ok) throw new Error("Failed to load invoice history.");
      const data = await resp.json();
      const invoices = Array.isArray(data.invoices) ? data.invoices : [];
      state.historyItems = invoices;
      if (!hasActiveHistoryFilters()) {
        updateHistoryBadge(data.count ?? invoices.length);
      }
      renderHistoryList(invoices);
    } catch (err) {
      showToast(err.message || "Could not load invoice history.", "error");
    } finally {
      if (el.historyLoading) el.historyLoading.classList.add("hidden");
    }
  }

  function openHistoryDrawer() {
    if (!el.historyDrawer || !el.historyBackdrop) return;
    state.historyDrawerOpen = true;
    el.historyBackdrop.classList.add("is-open");
    el.historyBackdrop.setAttribute("aria-hidden", "false");
    el.historyDrawer.classList.add("is-open");
    el.historyDrawer.setAttribute("aria-hidden", "false");
    fetchHistoryList();
    window.setTimeout(() => {
      if (el.historySearchInput) el.historySearchInput.focus();
    }, 120);
  }

  function closeHistoryDrawer() {
    if (!el.historyDrawer || !el.historyBackdrop) return;
    state.historyDrawerOpen = false;
    if (document.activeElement && el.historyDrawer.contains(document.activeElement)) {
      if (el.historyBtn && typeof el.historyBtn.focus === "function") {
        el.historyBtn.focus();
      } else if (typeof document.activeElement.blur === "function") {
        document.activeElement.blur();
      }
    }
    el.historyBackdrop.classList.remove("is-open");
    el.historyBackdrop.setAttribute("aria-hidden", "true");
    el.historyDrawer.classList.remove("is-open");
    el.historyDrawer.setAttribute("aria-hidden", "true");
  }

  async function loadInvoiceFromHistory(invoiceNumber) {
    try {
      const resp = await fetch(`/api/invoices/${encodeURIComponent(invoiceNumber)}`);
      if (!resp.ok) {
        const errData = await resp.json().catch(() => ({}));
        throw new Error(errData.detail || `Could not load ${invoiceNumber}.`);
      }
      const data = await resp.json();
      state.currentDraft = data.invoice;
      state.stickers = Array.isArray(data.stickers) ? data.stickers : [];
      state.stickerIndex = 0;
      state.stickerSlideDir = "next";
      state.changedFields = [];
      syncDerivedDraftWarnings(state.currentDraft);
      const partyLabel =
        state.currentDraft && state.currentDraft.party && state.currentDraft.party.name
          ? state.currentDraft.party.name
          : "Party";
      state.spokenReply = `Loaded #${invoiceNumber} for ${partyLabel} (${formatINR(
        state.currentDraft.grand_total
      )}).`;
      state.spokenReplyHi = "";
      state.lastIntent = null;
      state.thinkingSteps = [];
      state.orderConfirmed = false;
      renderAll();
      closeHistoryDrawer();
    } catch (err) {
      showToast(err.message || "Failed to load saved invoice.", "error");
    }
  }

  async function downloadHistoryInvoicePdf(invoiceNumber) {
    try {
      const resp = await fetch(`/api/invoices/${encodeURIComponent(invoiceNumber)}`);
      if (!resp.ok) {
        const errData = await resp.json().catch(() => ({}));
        throw new Error(errData.detail || `Could not load ${invoiceNumber}.`);
      }
      const data = await resp.json();
      await downloadPdfForDraft(data.invoice, "/api/export/invoice-pdf", "invoice");
    } catch (err) {
      showToast(err.message || "Could not download PDF.", "error");
    }
  }

  async function deleteHistoryInvoice(invoiceNumber) {
    try {
      const resp = await fetch(`/api/invoices/${encodeURIComponent(invoiceNumber)}`, {
        method: "DELETE",
      });
      if (!resp.ok) {
        const errData = await resp.json().catch(() => ({}));
        throw new Error(errData.detail || `Could not delete ${invoiceNumber}.`);
      }
      await Promise.all([fetchHistoryCount(), fetchHistoryList()]);
      if (!state.currentDraft) {
        await fetchNextInvoiceNumber();
      }
      showToast(`Deleted #${invoiceNumber} from history.`, "amber");
    } catch (err) {
      showToast(err.message || "Could not delete invoice.", "error");
    }
  }

  function shareOnWhatsApp() {
    const draft = state.currentDraft;
    if (!draft || !draft.items || draft.items.length === 0) {
      showToast("Create an order draft first before sharing on WhatsApp.", "amber");
      return;
    }

    saveCurrentDraftToHistory();

    const partyName = draft.party ? draft.party.name : "Walk-in Party";
    const lines = [
      `*Awaaz ChemAI — Order Summary*`,
      `Invoice: #${draft.invoice_number} (${draft.invoice_date})`,
      `Party: ${partyName}`,
      ``,
      ...draft.items.map((it, i) => {
        const rateText = it.rate && it.rate > 0 ? `@ ₹${it.rate}/${it.unit}` : `@ Rate Pending`;
        return `${i + 1}. ${it.product_name} — ${it.quantity} ${pluralizeContainer(
          it.container_type,
          it.quantity
        )} (${it.total_quantity} ${it.unit}) ${rateText} = ${formatINR(it.line_total)}`;
      }),
      ``,
      `Subtotal: ${formatINR(draft.subtotal)}`,
      draft.discount_percent > 0 ? `Discount (${draft.discount_percent}%): -${formatINR(draft.discount_amount)}` : null,
      draft.gst_mode === "IGST"
        ? `IGST (${draft.igst_rate}%): ${formatINR(draft.igst_amount)}`
        : `CGST (${draft.cgst_rate}%): ${formatINR(draft.cgst_amount)} | SGST (${draft.sgst_rate}%): ${formatINR(
            draft.sgst_amount
          )}`,
      `*Grand Total: ${formatINR(draft.grand_total)}*`,
      `Dispatch Stickers: ${state.stickers.length} labels ready`,
    ].filter(Boolean);

    const waUrl = `https://wa.me/?text=${encodeURIComponent(lines.join("\n"))}`;
    window.open(waUrl, "_blank", "noopener,noreferrer");
  }

  function resetAll() {
    state.processingRequestId += 1;
    stopProcessingFeedback();
    stopCurrentTtsAudio();
    clearSpaceStopTimer();
    if (state.isListening || state.recordingPendingStart) {
      state.suppressSubmitOnStop = true;
      stopVoiceCapture(0);
    }
    state.spaceHeld = false;
    state.currentDraft = null;
    state.stickers = [];
    state.stickerIndex = 0;
    state.sampleIndex = 0;
    state.changedFields = [];
    state.missingFields = [];
    state.ambiguities = [];
    state.lastTranscript = "";
    state.spokenReply = "";
    state.spokenReplyHi = "";
    state.lastIntent = null;
    state.thinkingSteps = [];
    state.orderConfirmed = false;
    el.trySampleLabel.textContent = DEMO_SAMPLES[0].label;
    el.transcriptText.textContent = DEFAULT_TRANSCRIPT_HINT;
    el.voiceTextInput.value = "";
    renderAll();
    fetchNextInvoiceNumber();
  }

  function runNextSample() {
    if (state.isProcessingOrder || state.isUploadingAudio) return;
    const sample = DEMO_SAMPLES[state.sampleIndex];
    state.sampleIndex = (state.sampleIndex + 1) % DEMO_SAMPLES.length;
    el.trySampleLabel.textContent = DEMO_SAMPLES[state.sampleIndex].label;
    processTranscript(sample.transcript);
  }

  function initLaunchSplash() {
    const splash = el.launchSplash;
    if (!splash) return;

    const prefersReducedMotion =
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    if (prefersReducedMotion) {
      splash.classList.add("hidden");
      document.body.classList.remove("is-splashing");
      state.splashActive = false;
      return;
    }

    state.splashActive = true;
    document.body.classList.add("is-splashing");

    let dismissed = false;
    let autoTimer = null;
    let cleanupTimer = null;

    const finishSplash = () => {
      if (cleanupTimer !== null) {
        window.clearTimeout(cleanupTimer);
        cleanupTimer = null;
      }
      splash.classList.add("hidden");
      state.splashActive = false;
      document.removeEventListener("keydown", onSplashKeydown);
    };

    const dismissSplash = (immediate = false) => {
      if (dismissed) return;
      dismissed = true;
      if (autoTimer !== null) {
        window.clearTimeout(autoTimer);
        autoTimer = null;
      }

      if (!immediate && el.splashLogoBadge && el.headerLogoIcon) {
        const from = el.splashLogoBadge.getBoundingClientRect();
        const to = el.headerLogoIcon.getBoundingClientRect();
        if (from.width > 0 && to.width > 0) {
          const dx = to.left + to.width / 2 - (from.left + from.width / 2);
          const dy = to.top + to.height / 2 - (from.top + from.height / 2);
          const scale = Math.max(0.3, Math.min(1, to.width / from.width));
          el.splashLogoBadge.style.animation = "none";
          el.splashLogoBadge.style.transform = "translate3d(0, 0, 0) scale(1)";
          void el.splashLogoBadge.offsetWidth;
          el.splashLogoBadge.style.transform = `translate3d(${dx.toFixed(1)}px, ${dy.toFixed(1)}px, 0) scale(${scale.toFixed(3)})`;
          el.splashLogoBadge.style.opacity = "0.15";
        }
      }

      splash.classList.add(immediate ? "is-skipping" : "is-exiting");
      document.body.classList.remove("is-splashing");
      cleanupTimer = window.setTimeout(finishSplash, immediate ? 240 : 480);
    };

    const onSplashKeydown = (e) => {
      if (e.key === "Escape" && state.splashActive) {
        e.preventDefault();
        dismissSplash(true);
      }
    };

    splash.addEventListener("click", () => dismissSplash(true));
    document.addEventListener("keydown", onSplashKeydown);
    autoTimer = window.setTimeout(() => dismissSplash(false), 1450);
  }

  function bindEvents() {
    el.micTrigger.addEventListener("click", startVoiceCapture);

    el.sttLangBtn.addEventListener("click", () => {
      state.sttLang = state.sttLang === "hi-IN" ? "en-IN" : "hi-IN";
      el.sttLangBtn.textContent = state.sttLang;
      if (state.isListening || state.recordingPendingStart) {
        state.suppressSubmitOnStop = true;
        stopVoiceCapture(0);
      }
    });

    // Hold Spacebar push-to-talk (prevent page scroll & focused button clicks)
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && state.historyDrawerOpen) {
        e.preventDefault();
        closeHistoryDrawer();
        return;
      }
      if (state.splashActive || state.historyDrawerOpen) return;
      if (e.code !== "Space" || e.ctrlKey || e.altKey || e.metaKey) return;
      if (isEditableTarget(e.target)) return;
      e.preventDefault();
      if (e.repeat) return;
      if (!state.spaceHeld) {
        state.spaceHeld = true;
        clearSpaceStopTimer();
        if (
          !state.isListening &&
          !state.recordingPendingStart &&
          !state.isUploadingAudio &&
          !state.isProcessingOrder
        ) {
          startVoiceCapture();
        }
      }
    });

    document.addEventListener("keyup", (e) => {
      if (e.code !== "Space" || e.ctrlKey || e.altKey || e.metaKey) return;
      if (isEditableTarget(e.target)) return;
      e.preventDefault();
      if (state.spaceHeld) {
        state.spaceHeld = false;
        // Brief flush delay so trailing audio/syllables are captured cleanly.
        stopVoiceCapture(250);
      }
    });

    el.voiceTextForm.addEventListener("submit", (e) => {
      e.preventDefault();
      processTranscript(el.voiceTextInput.value);
    });

    el.editVoiceBtn.addEventListener("click", () => {
      if (state.lastTranscript && !el.voiceTextInput.value.trim()) {
        el.voiceTextInput.value = state.lastTranscript;
      }
      el.voiceTextInput.focus();
      el.voiceTextInput.select();
    });

    el.ttsToggleBtn.addEventListener("click", () => {
      state.ttsMuted = !state.ttsMuted;
      if (state.ttsMuted) {
        stopCurrentTtsAudio();
      }
      updateTtsButton();
    });

    el.trySampleBtn.addEventListener("click", runNextSample);
    el.resetBtn.addEventListener("click", resetAll);
    el.voiceClearBtn.addEventListener("click", resetAll);

    // Inline tap-to-edit invoice discount %
    el.discountTrigger.addEventListener("click", () => {
      if (!state.currentDraft) return;
      startInlineEdit(
        el.discountTrigger,
        state.currentDraft.discount_percent ?? 0,
        { step: "0.5", min: "0", max: "100" },
        (newDiscount) => {
          const cloned = structuredClone(state.currentDraft);
          cloned.discount_percent = Math.min(100, Math.max(0, newDiscount));
          recalculateDraft(cloned, "discount_percent");
        }
      );
    });

    el.stickerPrevBtn.addEventListener("click", () => {
      if (state.stickers.length <= 1) return;
      state.stickerSlideDir = "prev";
      state.stickerIndex = (state.stickerIndex - 1 + state.stickers.length) % state.stickers.length;
      renderStickers();
    });

    el.stickerNextBtn.addEventListener("click", () => {
      if (state.stickers.length <= 1) return;
      state.stickerSlideDir = "next";
      state.stickerIndex = (state.stickerIndex + 1) % state.stickers.length;
      renderStickers();
    });

    el.downloadInvoiceBtn.addEventListener("click", () =>
      downloadPdf("/api/export/invoice-pdf", "invoice")
    );
    el.downloadStickersBtn.addEventListener("click", () =>
      downloadPdf("/api/export/stickers-pdf", "stickers")
    );
    el.shareWhatsappBtn.addEventListener("click", shareOnWhatsApp);
    if (el.confirmedDownloadInvoiceBtn) {
      el.confirmedDownloadInvoiceBtn.addEventListener("click", () =>
        downloadPdf("/api/export/invoice-pdf", "invoice")
      );
    }
    if (el.confirmedDownloadStickersBtn) {
      el.confirmedDownloadStickersBtn.addEventListener("click", () =>
        downloadPdf("/api/export/stickers-pdf", "stickers")
      );
    }
    if (el.confirmedShareWaBtn) {
      el.confirmedShareWaBtn.addEventListener("click", shareOnWhatsApp);
    }

    if (el.historyBtn) {
      el.historyBtn.addEventListener("click", openHistoryDrawer);
    }
    if (el.historyCloseBtn) {
      el.historyCloseBtn.addEventListener("click", closeHistoryDrawer);
    }
    if (el.historyBackdrop) {
      el.historyBackdrop.addEventListener("click", closeHistoryDrawer);
    }
    if (el.historySearchInput) {
      el.historySearchInput.addEventListener("input", () => {
        if (state.historySearchTimer !== null) {
          window.clearTimeout(state.historySearchTimer);
        }
        state.historySearchTimer = window.setTimeout(() => {
          fetchHistoryList();
        }, 220);
      });
    }
    if (el.historyDateFrom) {
      el.historyDateFrom.addEventListener("change", fetchHistoryList);
    }
    if (el.historyDateTo) {
      el.historyDateTo.addEventListener("change", fetchHistoryList);
    }
    if (el.historyClearFiltersBtn) {
      el.historyClearFiltersBtn.addEventListener("click", () => {
        if (el.historySearchInput) el.historySearchInput.value = "";
        if (el.historyDateFrom) el.historyDateFrom.value = "";
        if (el.historyDateTo) el.historyDateTo.value = "";
        fetchHistoryList();
      });
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    initLaunchSplash();
    updateTtsButton();
    bindEvents();
    renderAll();
    fetchHealth();
    fetchHistoryCount();
    fetchNextInvoiceNumber();
  });
})();
