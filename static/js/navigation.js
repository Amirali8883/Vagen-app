(() => {
    const root = document.documentElement;
    const header = document.querySelector(".site-header");
    let pending;
    let scrollFrame = 0;

    function updateHeaderSize() {
        scrollFrame = 0;
        const offset = window.scrollY;
        header?.classList.toggle("is-narrow", offset > 80 && offset <= 240);
        header?.classList.toggle("is-compact", offset > 240);
    }

    function scheduleHeaderUpdate() {
        if (!scrollFrame) scrollFrame = window.requestAnimationFrame(updateHeaderSize);
    }

    updateHeaderSize();
    window.addEventListener("scroll", scheduleHeaderUpdate, { passive: true });
    window.addEventListener("pageshow", scheduleHeaderUpdate);

    function clearLoading() {
        window.clearTimeout(pending);
        root.removeAttribute("data-page-loading");
    }

    document.addEventListener("click", (event) => {
        if (event.defaultPrevented || event.button !== 0 ||
            event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;

        const link = event.target instanceof Element ? event.target.closest("a[href]") : null;
        if (!(link instanceof HTMLAnchorElement) || link.hasAttribute("download") ||
            (link.target && link.target.toLowerCase() !== "_self")) return;

        const destination = new URL(link.href);
        if (destination.origin !== location.origin ||
            (destination.pathname === location.pathname && destination.search === location.search)) return;

        clearLoading();
        pending = window.setTimeout(() => root.setAttribute("data-page-loading", ""), 180);
    });

    window.addEventListener("pageswap", clearLoading);
    window.addEventListener("pagehide", clearLoading);
    window.addEventListener("pageshow", clearLoading);
})();
