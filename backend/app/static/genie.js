(() => {
  const TOKEN_KEY = "twiggy_access_token";

  const accountMenu = document.querySelector("#account-menu");
  const accountMenuToggle = document.querySelector("#account-menu-toggle");
  const accountDropdown = document.querySelector("#account-dropdown");
  const accountName = document.querySelector("#account-name");
  const accountEmail = document.querySelector("#account-email");
  const accountDiet = document.querySelector("#account-diet");
  const headerUserName = document.querySelector("#header-user-name");
  const headerUserAvatar = document.querySelector("#header-user-avatar");
  const agentNoticeCopy = document.querySelector("#agent-notice-copy");
  const suggestionChips = document.querySelectorAll(".suggestion-chip");
  const trackingSteps = document.querySelectorAll(".tracking-step");
  const cartItems = document.querySelector("#cart-items");
  const cartCount = document.querySelector("#cart-count");
  const cartTotal = document.querySelector("#cart-total");
  const refreshCart = document.querySelector("#refresh-cart");
  const signOut = document.querySelector("#sign-out");
  const chatForm = document.querySelector("#chat-form");
  const chatMessage = document.querySelector("#chat-message");
  const chatSend = document.querySelector("#chat-send");
  const clearChatButton = document.querySelector("#clear-chat");
  const voiceInputButton = document.querySelector("#voice-input");
  const voiceOutputButton = document.querySelector("#voice-output");
  const chatMessages = document.querySelector("#chat-messages");
  const welcomeCard = document.querySelector("#welcome-card");
  const suggestionRow = document.querySelector("#suggestion-row");
  const conversationEl = document.querySelector(".conversation");
  const chatError = document.querySelector("#chat-error");
  const toolTrace = document.querySelector("#tool-trace");
  const traceState = document.querySelector("#trace-state");
  const orderPreview = document.querySelector("#order-preview");
  const trackingCaption = document.querySelector(".tracking-caption");

  let accessToken = null;
  let chatHistory = [];
  let pendingConfirmation = null;
  let activeAssistantMessage = null;
  let activeAssistantText = "";
  let thinkingIndicator = null;
  let trackingAbortController = null;
  let voiceOutputEnabled = false;
  let speechRecognition = null;
  let isListening = false;

  const SpeechRecognitionCtor =
    window.SpeechRecognition || window.webkitSpeechRecognition || null;
  const speechSynth = "speechSynthesis" in window ? window.speechSynthesis : null;

  function stopSpeaking() {
    if (speechSynth) {
      speechSynth.cancel();
    }
  }

  function speakText(text) {
    if (!voiceOutputEnabled || !speechSynth || !text) {
      return;
    }
    stopSpeaking();
    const clean = String(text).replace(/\*\*/g, "").trim();
    if (!clean) return;
    const utterance = new SpeechSynthesisUtterance(clean);
    utterance.lang = "en-IN";
    speechSynth.speak(utterance);
  }

  const ORDER_STAGE_ORDER = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
  ];
  const ORDER_STAGE_LABELS = {
    PLACED: "Placed",
    ACCEPTED: "Accepted by restaurant",
    PREPARING: "Preparing your meal",
    OUT_FOR_DELIVERY: "Out for delivery",
    DELIVERED: "Delivered",
    CANCELLED: "Cancelled",
  };

  const money = new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  });

  function showAuthError(message) {
    if (message) {
      showChatError(message);
    }
  }

  function displayNameForProfile(profile) {
    if (profile.name && profile.name.trim()) {
      return profile.name.trim();
    }
    if (profile.email && profile.email.includes("@")) {
      return profile.email.split("@")[0];
    }
    return "Eval profile";
  }

  function showChatError(message) {
    chatError.textContent = message;
    chatError.hidden = !message;
  }

  function renderEmptyCart(message) {
    cartItems.replaceChildren();
    const empty = document.createElement("div");
    empty.className = "empty-state";
    const icon = document.createElement("span");
    icon.className = "basket-icon";
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = "+";
    const copy = document.createElement("p");
    copy.textContent = message;
    empty.append(icon, copy);
    cartItems.append(empty);
    cartCount.textContent = "0";
    cartTotal.textContent = money.format(0);
  }

  async function requestJson(path, options = {}) {
    const headers = new Headers(options.headers || {});
    headers.set("Content-Type", "application/json");
    if (accessToken) {
      headers.set("Authorization", `Bearer ${accessToken}`);
    }

    const response = await fetch(path, { ...options, headers });
    const body = await response.json();
    if (!response.ok) {
      throw new Error(body.detail || "The request could not be completed.");
    }
    return body;
  }

  function syncWelcomeVisibility() {
    const hasMessages = chatMessages.children.length > 0;
    if (welcomeCard) welcomeCard.hidden = hasMessages;
    if (suggestionRow) suggestionRow.hidden = hasMessages;
  }

  function showThinkingIndicator() {
    removeThinkingIndicator();
    const bubble = document.createElement("div");
    bubble.className = "chat-message assistant thinking";
    const dot = document.createElement("span");
    dot.className = "thinking-dot";
    dot.setAttribute("aria-hidden", "true");
    const label = document.createElement("span");
    label.textContent = "Genie is thinking…";
    bubble.append(dot, label);
    thinkingIndicator = bubble;
    chatMessages.append(bubble);
    syncWelcomeVisibility();
    scrollConversationToBottom();
  }

  function removeThinkingIndicator() {
    if (thinkingIndicator) {
      thinkingIndicator.remove();
      thinkingIndicator = null;
    }
  }

  async function removeCartItem(dishId) {
    if (!accessToken) return;
    try {
      await requestJson(`/api/cart/items/${encodeURIComponent(dishId)}`, {
        method: "DELETE",
      });
      await loadCart();
      showChatError("");
    } catch (error) {
      showChatError(error.message);
    }
  }

  async function loadCart() {
    const cart = await requestJson("/api/cart");
    cartItems.replaceChildren();

    if (cart.items.length === 0) {
      renderEmptyCart("Your cart is empty.");
      return;
    }

    for (const item of cart.items) {
      const line = document.createElement("div");
      line.className = "cart-line";
      const name = document.createElement("span");
      name.className = "cart-line-name";
      name.textContent = `${item.quantity} × ${item.dish.name}`;
      const actions = document.createElement("span");
      actions.className = "cart-line-actions";
      const price = document.createElement("span");
      price.className = "cart-line-price";
      price.textContent = money.format(item.line_total);
      const removeBtn = document.createElement("button");
      removeBtn.type = "button";
      removeBtn.className = "cart-remove";
      removeBtn.textContent = "×";
      removeBtn.title = `Remove ${item.dish.name}`;
      removeBtn.setAttribute("aria-label", `Remove ${item.dish.name}`);
      removeBtn.addEventListener("click", () => removeCartItem(item.dish.id));
      actions.append(price, removeBtn);
      line.append(name, actions);
      cartItems.append(line);
    }

    cartCount.textContent = String(cart.item_count);
    cartTotal.textContent = money.format(cart.total);
  }

  function setFormattedText(element, text) {
    element.replaceChildren();
    const lines = String(text || "").split("\n");
    lines.forEach((line, lineIndex) => {
      if (lineIndex > 0) {
        element.append(document.createElement("br"));
      }
      const segments = line.split(/(\*\*[^*]+\*\*)/g);
      for (const segment of segments) {
        if (segment.startsWith("**") && segment.endsWith("**") && segment.length > 4) {
          const strong = document.createElement("strong");
          strong.textContent = segment.slice(2, -2);
          element.append(strong);
        } else if (segment) {
          element.append(document.createTextNode(segment));
        }
      }
    });
  }

  function scrollConversationToBottom() {
    if (conversationEl) {
      conversationEl.scrollTop = conversationEl.scrollHeight;
    }
  }

  function appendMessage(role, text) {
    const message = document.createElement("div");
    message.className = `chat-message ${role}`;
    if (role === "assistant") {
      setFormattedText(message, text);
    } else {
      message.textContent = text;
    }
    chatMessages.append(message);
    syncWelcomeVisibility();
    scrollConversationToBottom();
    return message;
  }

  function updateTrackingSteps(status) {
    const activeIndex = ORDER_STAGE_ORDER.indexOf(status);
    for (const step of trackingSteps) {
      const stageIndex = ORDER_STAGE_ORDER.indexOf(step.dataset.stage);
      step.classList.toggle("active", activeIndex !== -1 && stageIndex <= activeIndex);
    }
  }

  function stopTrackingStream() {
    if (trackingAbortController) {
      trackingAbortController.abort();
      trackingAbortController = null;
    }
  }

  async function startTrackingStream(orderId) {
    stopTrackingStream();
    if (!accessToken) {
      return;
    }
    const controller = new AbortController();
    trackingAbortController = controller;
    let lastAnnouncedStatus = null;

    try {
      const response = await fetch(`/api/orders/${encodeURIComponent(orderId)}/events`, {
        headers: { Authorization: `Bearer ${accessToken}` },
        signal: controller.signal,
      });
      if (!response.ok) {
        return;
      }
      await readEventStream(response, (eventName, data) => {
        if (eventName !== "status" || !data.order) {
          return;
        }
        const status = data.order.status;
        const label = ORDER_STAGE_LABELS[status] || status;
        updateTrackingSteps(status);
        trackingCaption.textContent = `Order ${orderId.slice(0, 8)}… · ${label}`;
        if (lastAnnouncedStatus !== null && lastAnnouncedStatus !== status) {
          const updateText = `Order update (${orderId.slice(0, 8)}…): **${label}**.`;
          appendMessage("assistant", updateText);
        }
        lastAnnouncedStatus = status;
      });
    } catch (error) {
      if (error.name !== "AbortError") {
        // Leave the last known status visible if the SSE stream drops.
      }
    } finally {
      if (trackingAbortController === controller) {
        trackingAbortController = null;
      }
    }
  }

  function appendTrace(name, summary, argumentsValue = null) {
    const entry = document.createElement("div");
    entry.className = "trace-entry";
    const title = document.createElement("strong");
    title.textContent = name;
    const detail = document.createElement("span");
    detail.textContent = ` — ${summary}`;
    entry.append(title, detail);

    if (argumentsValue !== null) {
      const argumentsElement = document.createElement("pre");
      argumentsElement.textContent = JSON.stringify(argumentsValue, null, 2);
      entry.append(argumentsElement);
    }

    toolTrace.append(entry);
  }

  function clearPreview() {
    pendingConfirmation = null;
    orderPreview.replaceChildren();
    orderPreview.hidden = true;
    chatMessage.disabled = !accessToken;
    chatSend.disabled = !accessToken;
  }

  function renderPreview(preview) {
    if (
      !preview ||
      typeof preview.confirmation_id !== "string" ||
      !Array.isArray(preview.items)
    ) {
      showChatError("Genie received an invalid order preview. Please refresh the cart.");
      return;
    }

    pendingConfirmation = {
      confirmationId: preview.confirmation_id,
      requiresAdditionalConfirmation: Boolean(
        preview.requires_additional_confirmation,
      ),
    };
    orderPreview.replaceChildren();

    const heading = document.createElement("h3");
    heading.textContent = "Review your order";
    orderPreview.append(heading);

    for (const item of preview.items) {
      const line = document.createElement("div");
      line.className = "preview-line";
      const name = document.createElement("span");
      name.textContent = `${item.quantity} × ${item.dish.name}`;
      const price = document.createElement("strong");
      price.textContent = money.format(item.line_total);
      line.append(name, price);
      orderPreview.append(line);
    }

    const total = document.createElement("div");
    total.className = "preview-total";
    const totalLabel = document.createElement("span");
    totalLabel.textContent = "Total";
    const totalValue = document.createElement("span");
    totalValue.textContent = money.format(preview.total);
    total.append(totalLabel, totalValue);
    orderPreview.append(total);

    if (pendingConfirmation.requiresAdditionalConfirmation) {
      const label = document.createElement("label");
      label.className = "preview-confirmation";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      const text = document.createElement("span");
      text.textContent =
        "I explicitly confirm this order above ₹2,000.";
      label.append(checkbox, text);
      orderPreview.append(label);
      checkbox.addEventListener("change", () => {
        confirmButton.disabled = !checkbox.checked;
      });
    }

    const confirmButton = document.createElement("button");
    confirmButton.className = "preview-confirm-button";
    confirmButton.type = "button";
    confirmButton.textContent = "Confirm order";
    confirmButton.disabled =
      pendingConfirmation.requiresAdditionalConfirmation;
    confirmButton.addEventListener("click", confirmOrder);
    orderPreview.append(confirmButton);

    const editButton = document.createElement("button");
    editButton.className = "text-button";
    editButton.type = "button";
    editButton.textContent = "Keep editing";
    editButton.addEventListener("click", clearPreview);
    orderPreview.append(editButton);

    orderPreview.hidden = false;
    chatMessage.disabled = !accessToken;
    chatSend.disabled = !accessToken;
    showChatError("");
  }

  async function confirmOrder() {
    if (!pendingConfirmation || !accessToken) {
      return;
    }

    const confirmation = pendingConfirmation;
    const button = orderPreview.querySelector(".preview-confirm-button");
    button.disabled = true;
    showChatError("");

    try {
      const order = await requestJson("/api/genie/confirm-order", {
        method: "POST",
        body: JSON.stringify({
          confirmation_id: confirmation.confirmationId,
          high_value_confirmed:
            confirmation.requiresAdditionalConfirmation,
        }),
      });
      const orderMessage = `Order placed. Your order ID is ${order.order_id}.`;
      appendMessage("assistant", orderMessage);
      chatHistory.push({ role: "assistant", content: orderMessage });
      updateTrackingSteps(order.status);
      trackingCaption.textContent = `Order ${order.order_id.slice(0, 8)}… · ${ORDER_STAGE_LABELS[order.status] || order.status}`;
      clearPreview();
      await loadCart();
      startTrackingStream(order.order_id);
    } catch (error) {
      showChatError(error.message);
      button.disabled = false;
    }
  }

  function handleSseFrame(frame, onEvent) {
    let eventName = "message";
    const dataLines = [];
    for (const line of frame.split("\n")) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trimStart());
      }
    }
    if (dataLines.length > 0) {
      onEvent(eventName, JSON.parse(dataLines.join("\n")));
    }
  }

  async function readEventStream(response, onEvent) {
    if (!response.body) {
      throw new Error("The chat stream was empty.");
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      buffer = (buffer + decoder.decode(value, { stream: !done }))
        .replace(/\r\n/g, "\n");
      let frameEnd = buffer.indexOf("\n\n");
      while (frameEnd !== -1) {
        handleSseFrame(buffer.slice(0, frameEnd), onEvent);
        buffer = buffer.slice(frameEnd + 2);
        frameEnd = buffer.indexOf("\n\n");
      }
      if (done) {
        if (buffer.trim()) {
          handleSseFrame(buffer, onEvent);
        }
        return;
      }
    }
  }

  async function sendChat(message) {
    const history = chatHistory.slice(-10);
    chatHistory.push({ role: "user", content: message });
    appendMessage("user", message);
    showThinkingIndicator();
    activeAssistantMessage = null;
    activeAssistantText = "";
    let chatHadError = false;
    showChatError("");
    traceState.textContent = "Working…";
    toolTrace.replaceChildren();
    chatMessage.disabled = true;
    chatSend.disabled = true;

    try {
      const response = await fetch("/api/genie/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${accessToken}`,
        },
        body: JSON.stringify({ message, history }),
      });

      if (!response.ok) {
        const body = await response.json();
        throw new Error(body.detail || "Genie could not start this chat.");
      }

      await readEventStream(response, (eventName, data) => {
        if (eventName === "text") {
          removeThinkingIndicator();
          if (!activeAssistantMessage) {
            activeAssistantMessage = appendMessage("assistant", "");
          }
          activeAssistantText += data.text;
          setFormattedText(activeAssistantMessage, activeAssistantText);
          scrollConversationToBottom();
        } else if (eventName === "tool_call") {
          if (thinkingIndicator) {
            const label = thinkingIndicator.querySelector("span:last-child");
            if (label) label.textContent = `Genie is using ${data.name}…`;
          }
          appendTrace(data.name, "calling tool", data.arguments);
        } else if (eventName === "tool_result") {
          appendTrace(data.name, data.summary);
          if (data.ok && data.name === "add_to_cart") {
            loadCart().catch(() => {});
          }
        } else if (eventName === "preview") {
          renderPreview(data.preview);
          loadCart().catch(() => {});
        } else if (eventName === "error") {
          chatHadError = true;
          showChatError(data.message);
          traceState.textContent = "Stopped";
        } else if (eventName === "done") {
          if (!chatHadError) {
            traceState.textContent = "Complete";
          }
        }
      });

      if (activeAssistantText) {
        chatHistory.push({
          role: "assistant",
          content: activeAssistantText,
        });
        speakText(activeAssistantText);
      }
    } catch (error) {
      removeThinkingIndicator();
      showChatError(error.message);
      traceState.textContent = "Error";
    } finally {
      removeThinkingIndicator();
      if (!pendingConfirmation) {
        chatMessage.disabled = !accessToken;
        chatSend.disabled = !accessToken;
      }
      chatMessage.focus();
    }
  }

  async function loadChatHistory() {
    const data = await requestJson("/api/genie/history");
    chatMessages.replaceChildren();
    chatHistory = [];
    for (const msg of data.messages || []) {
      appendMessage(msg.role, msg.content);
      chatHistory.push({ role: msg.role, content: msg.content });
    }
    syncWelcomeVisibility();
  }

  async function connectAccount(token) {
    accessToken = token;
    try {
      const profile = await requestJson("/api/me");
      await loadCart();
      await loadChatHistory();
      if (accountDropdown) accountDropdown.hidden = true;
      if (accountMenuToggle) accountMenuToggle.setAttribute("aria-expanded", "false");
      refreshCart.disabled = false;
      chatMessage.disabled = false;
      chatSend.disabled = false;
      clearChatButton.disabled = false;
      const displayName = displayNameForProfile(profile);
      if (accountName) accountName.textContent = displayName;
      accountEmail.textContent = profile.email || "Eval test profile";
      accountDiet.replaceChildren();
      const dietBadge = document.createElement("span");
      dietBadge.className = `diet-badge ${profile.diet}`;
      dietBadge.textContent = profile.diet === "nonveg" ? "non-veg" : profile.diet;
      const cityText = document.createTextNode(` · ${profile.city}`);
      accountDiet.append(dietBadge, cityText);
      headerUserName.textContent = displayName;
      headerUserAvatar.textContent = displayName.charAt(0).toUpperCase();
      agentNoticeCopy.textContent =
        "Genie will show a cart preview and wait for your confirmation before placing an order.";
      showChatError("");
    } catch (error) {
      accessToken = null;
      sessionStorage.removeItem(TOKEN_KEY);
      window.location.replace("/login");
    }
  }

  chatForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = chatMessage.value.trim();
    if (!message || !accessToken) {
      return;
    }
    if (pendingConfirmation) {
      clearPreview();
    }
    chatMessage.value = "";
    await sendChat(message);
  });

  chatMessage.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      chatForm.requestSubmit();
    }
  });

  for (const chip of suggestionChips) {
    chip.addEventListener("click", async () => {
      const prompt = chip.textContent.trim();
      if (!accessToken) {
        chatMessage.value = prompt;
        showChatError("Sign in to chat with Genie.");
        return;
      }
      if (pendingConfirmation) {
        clearPreview();
      }
      chatMessage.value = "";
      await sendChat(prompt);
    });
  }

  refreshCart.addEventListener("click", async () => {
    refreshCart.disabled = true;
    try {
      await loadCart();
      showAuthError("");
    } catch (error) {
      showAuthError(error.message);
    } finally {
      refreshCart.disabled = !accessToken;
    }
  });

  clearChatButton.addEventListener("click", async () => {
    if (!accessToken) return;
    clearChatButton.disabled = true;
    try {
      await requestJson("/api/genie/history", { method: "DELETE" });
      chatHistory = [];
      chatMessages.replaceChildren();
      syncWelcomeVisibility();
      showChatError("");
    } catch (error) {
      showChatError(error.message);
    } finally {
      clearChatButton.disabled = !accessToken;
    }
  });

  if (accountMenuToggle && accountDropdown && accountMenu) {
    accountMenuToggle.addEventListener("click", () => {
      const opening = accountDropdown.hidden;
      accountDropdown.hidden = !opening;
      accountMenuToggle.setAttribute("aria-expanded", String(opening));
    });

    document.addEventListener("click", (event) => {
      if (!accountMenu.contains(event.target)) {
        accountDropdown.hidden = true;
        accountMenuToggle.setAttribute("aria-expanded", "false");
      }
    });

    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        accountDropdown.hidden = true;
        accountMenuToggle.setAttribute("aria-expanded", "false");
      }
    });
  }

  if (voiceInputButton && SpeechRecognitionCtor) {
    voiceInputButton.hidden = false;
    speechRecognition = new SpeechRecognitionCtor();
    speechRecognition.lang = "en-IN";
    speechRecognition.continuous = false;
    speechRecognition.interimResults = false;
    speechRecognition.maxAlternatives = 1;

    let baseTranscript = "";

    speechRecognition.addEventListener("start", () => {
      isListening = true;
      baseTranscript = chatMessage.value.trim();
      voiceInputButton.classList.add("listening");
      voiceInputButton.setAttribute("aria-pressed", "true");
      voiceInputButton.title = "Listening… click to stop";
    });

    speechRecognition.addEventListener("end", () => {
      isListening = false;
      voiceInputButton.classList.remove("listening");
      voiceInputButton.setAttribute("aria-pressed", "false");
      voiceInputButton.title = "Speak your order";
    });

    speechRecognition.addEventListener("result", (event) => {
      const finalParts = [];
      let interimPart = "";
      for (let i = 0; i < event.results.length; i += 1) {
        const result = event.results[i];
        const text = (result?.[0]?.transcript || "").trim();
        if (!text) continue;
        if (result.isFinal) {
          if (finalParts[finalParts.length - 1] !== text) {
            finalParts.push(text);
          }
        } else {
          interimPart = text;
        }
      }
      const spoken = [...finalParts, interimPart].filter(Boolean).join(" ").trim();
      if (!spoken) return;
      chatMessage.value = baseTranscript ? `${baseTranscript} ${spoken}` : spoken;
      chatMessage.focus();
    });

    speechRecognition.addEventListener("error", (event) => {
      if (event.error && event.error !== "aborted" && event.error !== "no-speech") {
        showChatError(`Voice input error: ${event.error}.`);
      }
    });

    voiceInputButton.addEventListener("click", () => {
      if (!accessToken) {
        showChatError("Sign in to use voice ordering.");
        return;
      }
      if (isListening) {
        speechRecognition.stop();
      } else {
        stopSpeaking();
        showChatError("");
        try {
          speechRecognition.start();
        } catch (_err) {
          // Ignore duplicate start calls while recognition is winding down.
        }
      }
    });
  }

  if (voiceOutputButton && speechSynth) {
    voiceOutputButton.hidden = false;
    voiceOutputButton.addEventListener("click", () => {
      voiceOutputEnabled = !voiceOutputEnabled;
      voiceOutputButton.setAttribute("aria-pressed", String(voiceOutputEnabled));
      voiceOutputButton.title = voiceOutputEnabled
        ? "Voice replies on (click to mute)"
        : "Read replies aloud";
      if (!voiceOutputEnabled) {
        stopSpeaking();
      }
    });
  }

  signOut.addEventListener("click", () => {
    stopSpeaking();
    stopTrackingStream();
    sessionStorage.removeItem(TOKEN_KEY);
    accessToken = null;
    window.location.href = "/login";
  });

  renderEmptyCart("Sign in to see your cart.");
  const savedToken = sessionStorage.getItem(TOKEN_KEY);
  if (savedToken) {
    connectAccount(savedToken);
  } else {
    window.location.replace("/login");
  }
})();
