(() => {
  const authForm = document.querySelector("#auth-form");
  const authError = document.querySelector("#auth-error");
  const authModeToggle = document.querySelector("#auth-mode-toggle");
  const authSubmit = document.querySelector("#auth-submit");
  const signupFields = document.querySelector("#signup-fields");
  const signedInPanel = document.querySelector("#signed-in-panel");
  const accountTitle = document.querySelector("#account-title");
  const accountEmail = document.querySelector("#account-email");
  const accountDiet = document.querySelector("#account-diet");
  const headerProfileCity = document.querySelector("#header-profile-city");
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
  const chatMessages = document.querySelector("#chat-messages");
  const conversationEl = document.querySelector(".conversation");
  const chatError = document.querySelector("#chat-error");
  const toolTrace = document.querySelector("#tool-trace");
  const traceState = document.querySelector("#trace-state");
  const orderPreview = document.querySelector("#order-preview");
  const trackingCaption = document.querySelector(".tracking-caption");

  let accessToken = null;
  let signupMode = false;
  let chatHistory = [];
  let pendingConfirmation = null;
  let activeAssistantMessage = null;
  let activeAssistantText = "";
  let trackingAbortController = null;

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
    authError.textContent = message;
    authError.hidden = !message;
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
      const price = document.createElement("span");
      price.className = "cart-line-price";
      price.textContent = money.format(item.line_total);
      line.append(name, price);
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
          if (!activeAssistantMessage) {
            activeAssistantMessage = appendMessage("assistant", "");
          }
          activeAssistantText += data.text;
          setFormattedText(activeAssistantMessage, activeAssistantText);
          scrollConversationToBottom();
        } else if (eventName === "tool_call") {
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
      }
    } catch (error) {
      showChatError(error.message);
      traceState.textContent = "Error";
    } finally {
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
  }

  async function connectAccount(token) {
    accessToken = token;
    try {
      const profile = await requestJson("/api/me");
      await loadCart();
      await loadChatHistory();
      authForm.hidden = true;
      signedInPanel.hidden = false;
      refreshCart.disabled = false;
      chatMessage.disabled = false;
      chatSend.disabled = false;
      clearChatButton.disabled = false;
      accountTitle.textContent = "Your account";
      accountEmail.textContent = profile.email || "Eval test profile";
      accountDiet.textContent = `${profile.diet} · ${profile.city}`;
      headerProfileCity.textContent = profile.city;
      agentNoticeCopy.textContent =
        "Genie will show a cart preview and wait for your confirmation before placing an order.";
      showAuthError("");
    } catch (error) {
      accessToken = null;
      throw error;
    }
  }

  authModeToggle.addEventListener("click", () => {
    signupMode = !signupMode;
    signupFields.hidden = !signupMode;
    authSubmit.textContent = signupMode ? "Create account" : "Sign in";
    authModeToggle.textContent = signupMode
      ? "Already have an account? Sign in"
      : "Create an account";
    document.querySelector("#auth-password").autocomplete = signupMode
      ? "new-password"
      : "current-password";
    showAuthError("");
  });

  authForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    showAuthError("");
    const formData = new FormData(authForm);
    const email = String(formData.get("email")).trim();
    const password = String(formData.get("password"));
    let path = "/api/auth/login";
    let body = { email, password };

    if (signupMode) {
      path = "/api/auth/signup";
      body = {
        ...body,
        diet: String(formData.get("diet")),
        city: String(formData.get("city")).trim(),
        allergens: String(formData.get("allergens"))
          .split(",")
          .map((allergen) => allergen.trim())
          .filter(Boolean),
        budget: Number(formData.get("budget")),
        address: String(formData.get("address")).trim() || null,
      };
    }

    try {
      const result = await requestJson(path, {
        method: "POST",
        body: JSON.stringify(body),
      });
      await connectAccount(result.token);
    } catch (error) {
      showAuthError(error.message);
    }
  });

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
      showChatError("");
    } catch (error) {
      showChatError(error.message);
    } finally {
      clearChatButton.disabled = !accessToken;
    }
  });

  signOut.addEventListener("click", () => {
    stopTrackingStream();
    accessToken = null;
    chatHistory = [];
    pendingConfirmation = null;
    activeAssistantMessage = null;
    activeAssistantText = "";
    signedInPanel.hidden = true;
    authForm.hidden = false;
    accountTitle.textContent = "Sign in to Twiggy";
    agentNoticeCopy.textContent =
      "Sign in to chat. Genie will show a cart preview and wait for your confirmation before placing an order.";
    refreshCart.disabled = true;
    chatMessage.disabled = true;
    chatSend.disabled = true;
    clearChatButton.disabled = true;
    headerProfileCity.textContent = "Sign in to load profile";
    updateTrackingSteps("PLACED");
    trackingCaption.textContent = "Your order updates will appear here.";
    chatMessages.replaceChildren();
    toolTrace.textContent = "Tool calls will appear here during a chat.";
    traceState.textContent = "Ready";
    orderPreview.replaceChildren();
    orderPreview.hidden = true;
    showChatError("");
    renderEmptyCart("Sign in to see your cart.");
  });

  renderEmptyCart("Sign in to see your cart.");
})();
