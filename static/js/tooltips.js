(() => {
    const tooltip = document.createElement("div");
    tooltip.className = "control-tooltip";
    tooltip.setAttribute("popover", "manual");
    tooltip.setAttribute("aria-hidden", "true"); // The controls already have accessible names.
    if (!tooltip.showPopover) return;

    let hovered = null;
    let focused = null;
    let owner = null;
    let timer;
    let lastClosed = -Infinity;

    function trigger(element) {
        return element instanceof Element ? element.closest("[data-tooltip]:enabled") : null;
    }

    function hide() {
        if (!owner) return;
        tooltip.hidePopover();
        owner = null;
        lastClosed = performance.now();
    }

    function position() {
        const bounds = owner.getBoundingClientRect();
        const width = tooltip.offsetWidth;
        const height = tooltip.offsetHeight;
        const left = Math.max(8, Math.min(bounds.left + (bounds.width - width) / 2,
            document.documentElement.clientWidth - width - 8));
        const top = bounds.bottom + height + 16 <= window.innerHeight
            ? bounds.bottom + 8 : bounds.top - height - 8;
        tooltip.style.transform = `translate(${left}px, ${Math.max(8, top)}px)`;
    }

    function show(next) {
        if (next.disabled || !next.getClientRects().length) return;
        const container = next.closest("dialog[open]") || document.body;
        if (tooltip.parentElement !== container) {
            hide();
            container.append(tooltip);
        }
        tooltip.textContent = next.dataset.tooltip;
        if (!owner) tooltip.showPopover();
        owner = next;
        position();
    }

    function update() {
        clearTimeout(timer);
        const next = hovered || focused;
        if (next === owner) return;
        if (!next) timer = setTimeout(hide, 120); // Give the pointer time to cross the gap.
        else if (owner || performance.now() - lastClosed < 300) show(next);
        else timer = setTimeout(() => show(next), 450);
    }

    function dismiss() {
        clearTimeout(timer);
        hovered = focused = null;
        hide();
        lastClosed = -Infinity;
    }

    document.addEventListener("pointerover", (event) => {
        if (event.pointerType === "touch") return;
        const next = tooltip.contains(event.target) ? owner : trigger(event.target);
        if (next === hovered) return;
        hovered = next;
        update();
    });
    document.addEventListener("pointerout", (event) => {
        if (event.pointerType === "touch" || !hovered) return;
        if (hovered.contains(event.relatedTarget) || tooltip.contains(event.relatedTarget)) return;
        hovered = trigger(event.relatedTarget);
        update();
    });
    document.addEventListener("focusin", (event) => {
        focused = event.target.matches(":focus-visible") ? trigger(event.target) : null;
        update();
    });
    document.addEventListener("focusout", (event) => {
        if (!focused || !focused.contains(event.target)) return;
        focused = null;
        update();
    });
    document.addEventListener("click", dismiss, true);
    document.addEventListener("close", (event) => {
        if (event.target.contains(owner)) dismiss();
    }, true);
    document.addEventListener("keydown", (event) => {
        if (event.key !== "Escape" || !owner) return;
        dismiss();
        event.preventDefault();
    }, true);
    window.addEventListener("scroll", () => { if (owner) position(); }, { capture: true, passive: true });
    window.addEventListener("resize", () => { if (owner) position(); });
})();
