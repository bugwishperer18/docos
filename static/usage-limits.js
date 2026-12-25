(() => {
  const { limits, dailyLimit, payments } = document.currentScript.dataset;
  const DAILY_LIMIT = Number(dailyLimit);
  const limited = limits === "1";
  const proOnSale = payments === "1";
  const usageKey = () => `docos:usage:${new Date().toISOString().slice(0, 10)}`;
  const proKey = "docos:pro";
  const licenseKey = "docos:license";
  const entitlementKey = "docos:entitlement";

  const returnParams = () => {
    const search = new URLSearchParams(window.location.search);
    const fragment = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    fragment.forEach((value, key) => search.set(key, value));
    return search;
  };

  const readNumber = (key) => {
    const value = Number(localStorage.getItem(key) || "0");
    return Number.isFinite(value) ? value : 0;
  };

  const isPro = () => localStorage.getItem(proKey) === "active" && Boolean(localStorage.getItem(entitlementKey));

  const usage = () => readNumber(usageKey());

  const remaining = () => Math.max(DAILY_LIMIT - usage(), 0);

  const writeUsage = (value) => {
    localStorage.setItem(usageKey(), String(Math.max(value, 0)));
  };

  const activatePro = ({ token, keyPrefix, plan }) => {
    localStorage.setItem(proKey, "active");
    localStorage.setItem(entitlementKey, token);
    localStorage.setItem(licenseKey, keyPrefix || "DOCOS-PRO");
    localStorage.setItem("docos:plan", plan || "pro");
  };

  const deactivatePro = () => {
    localStorage.removeItem(proKey);
    localStorage.removeItem(licenseKey);
    localStorage.removeItem(entitlementKey);
    localStorage.removeItem("docos:plan");
  };

  const toolForms = () => Array.from(document.querySelectorAll('form[method="post" i]'))
    .filter((form) => !form.matches("[data-pro-activation]"));

  const renderMeter = () => {
    const existing = document.querySelector("[data-usage-meter]");
    const forms = toolForms();
    const shouldShow = limited && (forms.length > 0 || location.pathname === "/" || location.pathname === "/pro" || location.pathname === "/pricing");
    if (!shouldShow) {
      existing?.remove();
      return;
    }

    const node = existing || document.createElement("section");
    node.className = "usage-meter";
    node.dataset.usageMeter = "true";

    if (isPro()) {
      node.innerHTML = `
        <div class="usage-summary">
          <strong>Pro active</strong>
          <span>Unlimited exports in this browser</span>
        </div>
        <button class="secondary danger-outline" type="button" data-pro-deactivate>Deactivate</button>
      `;
    } else {
      node.innerHTML = `
        <div class="usage-summary">
          <strong>${remaining()} exports left today</strong>
          <span>${proOnSale ? "Free plan resets daily" : "Resets daily"}</span>
        </div>
        ${proOnSale ? '<a class="secondary link-button" href="/pro">View Pro</a>' : ""}
      `;
    }

    const slot = document.querySelector("[data-usage-slot]");
    if (!existing && slot) {
      slot.append(node);
    } else if (!existing) {
      const hero = document.querySelector(".band");
      const target = hero || document.querySelector(".topbar");
      target?.insertAdjacentElement("afterend", node);
    }

    node.querySelector("[data-pro-deactivate]")?.addEventListener("click", () => {
      deactivatePro();
      renderMeter();
      renderProStatus("Pro has been deactivated in this browser.");
    });
  };

  const showLimitMessage = (form) => {
    let alert = document.querySelector("[data-usage-alert]");
    if (!alert) {
      alert = document.createElement("div");
      alert.className = "alert usage-alert";
      alert.dataset.usageAlert = "true";
      form.insertAdjacentElement("beforebegin", alert);
    }
    alert.innerHTML = `You have used all ${DAILY_LIMIT} of today's exports in this browser. ${proOnSale
      ? '<a href="/pro">Upgrade to Pro</a> for unlimited exports.'
      : "You can export again tomorrow."}`;
    alert.scrollIntoView({ block: "center", behavior: "smooth" });
  };

  const canExport = (form) => {
    if (!limited || isPro() || usage() < DAILY_LIMIT) return true;
    showLimitMessage(form);
    renderMeter();
    return false;
  };

  const recordExport = () => {
    if (!limited || isPro()) return;
    writeUsage(usage() + 1);
    renderMeter();
  };

  window.DocOSUsage = { canExport, recordExport };

  const bindLimits = () => {
    toolForms().forEach((form) => {
      if (form.dataset.usageBound === "true") return;
      form.dataset.usageBound = "true";
      form.addEventListener("submit", (event) => {
        // Tools that run in the browser count an export when it succeeds, not when it starts.
        if (form.dataset.localTool && !form.dataset.sendToHost) return;
        if (!canExport(form)) {
          event.preventDefault();
          return;
        }
        recordExport();
      });
    });
  };

  const renderProStatus = (message) => {
    const status = document.querySelector("[data-pro-status]");
    if (status) status.textContent = message;
  };

  const renderCheckoutStatus = (message) => {
    const status = document.querySelector("[data-checkout-status]");
    if (status) status.textContent = message;
  };

  const renderCheckoutRedeemStatus = (message) => {
    const status = document.querySelector("[data-checkout-redeem-status]");
    if (status) status.textContent = message;
  };

  const renderRecoveryStatus = (message) => {
    const status = document.querySelector("[data-recovery-status]");
    if (status) status.textContent = message;
  };

  const renderBillingPortalStatus = (message) => {
    const status = document.querySelector("[data-billing-portal-status]");
    if (status) status.textContent = message;
  };

  const bindProActivation = () => {
    const form = document.querySelector("[data-pro-activation]");
    if (!form || form.dataset.proBound === "true") return;
    form.dataset.proBound = "true";
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const input = form.querySelector('input[name="license_key"]');
      const email = form.querySelector('input[name="email"]')?.value || "";
      const key = (input?.value || "").trim();
      if (!/^DOCOS-PRO-[A-Z0-9-]{4,}$/i.test(key)) {
        renderProStatus("Enter a license key that starts with DOCOS-PRO-.");
        input?.focus();
        return;
      }
      renderProStatus("Verifying license...");
      try {
        const response = await fetch("/api/license/verify", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ license_key: key, email }),
        });
        const result = await response.json();
        if (!response.ok || !result.ok) {
          throw new Error(result.error || "License key could not be verified.");
        }
        activatePro({ token: result.token, keyPrefix: result.key_prefix, plan: result.plan });
        writeUsage(0);
        renderProStatus(`Pro is active in this browser. Entitlement expires in ${result.expires_days} days.`);
        renderMeter();
        bindBillingPortal();
      } catch (error) {
        deactivatePro();
        renderMeter();
        renderProStatus(error.message || "License verification failed.");
      }
    });
  };

  const bindCheckout = () => {
    const form = document.querySelector("[data-checkout-form]");
    if (!form || form.dataset.checkoutBound === "true") return;
    form.dataset.checkoutBound = "true";
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const selectedPlan = form.querySelector('input[name="plan"]:checked')?.value || "monthly";
      renderCheckoutStatus("Preparing checkout...");
      try {
        const response = await fetch("/api/checkout/start", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ plan: selectedPlan }),
        });
        const result = await response.json();
        if (!response.ok || !result.ok) {
          throw new Error(result.error || "Checkout is not connected yet.");
        }
        window.location.href = result.checkout_url;
      } catch (error) {
        renderCheckoutStatus(error.message || "Checkout is not connected yet.");
      }
    });
  };

  const bindLicenseRecovery = () => {
    const form = document.querySelector("[data-license-recovery]");
    if (!form || form.dataset.recoveryBound === "true") return;
    form.dataset.recoveryBound = "true";
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const email = form.querySelector('input[name="email"]')?.value || "";
      const button = form.querySelector("button");
      button?.setAttribute("disabled", "disabled");
      renderRecoveryStatus("Preparing a secure recovery email...");
      try {
        const response = await fetch("/api/license/recover", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email }),
        });
        const result = await response.json();
        if (!response.ok || !result.ok) {
          throw new Error(result.error || "Recovery email could not be sent.");
        }
        renderRecoveryStatus(result.message || "If a Pro license exists for this email, we'll send a secure activation link.");
      } catch (error) {
        renderRecoveryStatus(error.message || "Recovery email could not be sent.");
      } finally {
        button?.removeAttribute("disabled");
      }
    });
  };

  const bindRecoveryRedemption = () => {
    const params = returnParams();
    const token = params.get("recovery_token");
    if (!token) return;
    renderRecoveryStatus("Activating Pro from your recovery link...");
    fetch("/api/license/redeem-recovery", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    })
      .then(async (response) => {
        const result = await response.json();
        if (!response.ok || !result.ok) throw new Error(result.error || "Recovery link could not activate Pro.");
        activatePro({ token: result.token, keyPrefix: result.key_prefix, plan: result.plan });
        writeUsage(0);
        renderRecoveryStatus(`Pro is active in this browser. Entitlement expires in ${result.expires_days} days.`);
        renderMeter();
        history.replaceState({}, document.title, location.pathname);
      })
      .catch((error) => {
        renderRecoveryStatus(error.message || "Recovery link could not activate Pro.");
      });
  };

  const bindBillingPortal = () => {
    const panel = document.querySelector("[data-billing-portal]");
    const button = document.querySelector("[data-billing-portal-button]");
    if (!panel || !button) return;
    if (isPro()) panel.hidden = false;
    if (button.dataset.portalBound === "true") return;
    button.dataset.portalBound = "true";
    button.addEventListener("click", async () => {
      const token = localStorage.getItem(entitlementKey);
      if (!token) {
        renderBillingPortalStatus("Activate Pro in this browser before opening billing.");
        return;
      }
      button.setAttribute("disabled", "disabled");
      renderBillingPortalStatus("Opening Stripe billing portal...");
      try {
        const response = await fetch("/api/billing/portal", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ token }),
        });
        const result = await response.json();
        if (!response.ok || !result.ok) {
          throw new Error(result.error || "Billing portal is not available yet.");
        }
        window.location.href = result.portal_url;
      } catch (error) {
        renderBillingPortalStatus(error.message || "Billing portal is not available yet.");
        button.removeAttribute("disabled");
      }
    });
  };

  const bindCheckoutRedemption = () => {
    const panel = document.querySelector("[data-checkout-return]");
    const form = document.querySelector("[data-checkout-redeem]");
    if (!panel || !form || form.dataset.checkoutRedeemBound === "true") return;
    const params = returnParams();
    const checkoutState = params.get("checkout");
    const sessionId = params.get("session_id") || "";
    if (checkoutState === "cancelled") {
      panel.hidden = false;
      panel.querySelector("h2").textContent = "Checkout was cancelled";
      panel.querySelector("p").textContent = "No payment was completed. You can restart checkout whenever Pro becomes useful.";
      form.hidden = true;
      panel.scrollIntoView({ block: "start", behavior: "smooth" });
      return;
    }
    if (checkoutState !== "success") return;
    panel.hidden = false;
    form.dataset.checkoutRedeemBound = "true";
    form.querySelector('input[name="session_id"]').value = sessionId;
    if (!sessionId) {
      renderCheckoutRedeemStatus("Checkout succeeded, but Stripe did not return a session ID. Use your license key or contact support.");
      form.querySelector("button")?.setAttribute("disabled", "disabled");
    } else {
      renderCheckoutRedeemStatus("Enter the email used at checkout to activate Pro.");
    }
    panel.scrollIntoView({ block: "start", behavior: "smooth" });
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const email = form.querySelector('input[name="email"]')?.value || "";
      const button = form.querySelector("button");
      button?.setAttribute("disabled", "disabled");
      renderCheckoutRedeemStatus("Confirming payment and creating your Pro entitlement...");
      try {
        const response = await fetch("/api/checkout/redeem", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_id: sessionId, email }),
        });
        const result = await response.json();
        if (!response.ok || !result.ok) {
          throw new Error(result.error || "Checkout could not be activated yet.");
        }
        activatePro({ token: result.token, keyPrefix: result.key_prefix, plan: result.plan });
        writeUsage(0);
        renderCheckoutRedeemStatus(`Pro is active in this browser. Entitlement expires in ${result.expires_days} days.`);
        renderMeter();
        bindBillingPortal();
      } catch (error) {
        renderCheckoutRedeemStatus(error.message || "Checkout activation failed.");
      } finally {
        button?.removeAttribute("disabled");
      }
    });
  };

  const refreshEntitlement = async () => {
    const token = localStorage.getItem(entitlementKey);
    if (!token) return;
    try {
      const response = await fetch("/api/license/status", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token }),
      });
      if (!response.ok) {
        deactivatePro();
        renderMeter();
      }
    } catch {
      // Keep the signed local entitlement during temporary offline/server issues.
    }
  };

  bindLimits();
  bindProActivation();
  bindCheckout();
  bindLicenseRecovery();
  bindCheckoutRedemption();
  bindRecoveryRedemption();
  bindBillingPortal();
  renderMeter();
  bindBillingPortal();
  refreshEntitlement();
})();
