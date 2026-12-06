(() => {
    const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");

    for (const gallery of document.querySelectorAll("[data-card-gallery]")) {
        const viewport = gallery.querySelector("[data-carousel-viewport]");
        const track = gallery.querySelector("[data-card-gallery-photos]");
        const livePreview = gallery.closest("[data-profile-portal]");
        if (!livePreview && track.childElementCount < 2) continue;
        const controls = gallery.querySelector("[data-carousel-controls]");
        const previous = controls.querySelector("[data-carousel-prev]");
        const next = controls.querySelector("[data-carousel-next]");
        const dots = controls.querySelector("[data-carousel-dots]");
        const status = gallery.querySelector("[data-carousel-status]");
        let active = 0;
        let animation;
        let drag;

        function paintSelection(announce = false) {
            const count = track.childElementCount;
            track.style.setProperty("--carousel-position", `${active * -100}%`);
            previous.setAttribute("aria-disabled", String(active === 0));
            next.setAttribute("aria-disabled", String(active >= count - 1));
            for (let index = 0; index < count; index++) {
                track.children[index].setAttribute("aria-hidden", String(index !== active));
                if (index === active) dots.children[index].setAttribute("aria-current", "true");
                else dots.children[index].removeAttribute("aria-current");
            }
            if (announce) {
                track.children[active].querySelector("img").loading = "eager";
                status.textContent = `Bilde ${active + 1} av ${count}`;
            }
        }

        function position() {
            const transform = getComputedStyle(track).transform;
            return transform === "none" ? 0 : new DOMMatrixReadOnly(transform).m41;
        }

        function select(index, velocity = 0, fromDrag = false) {
            const target = Math.min(Math.max(index, 0), track.childElementCount - 1);
            if (target < 0 || (target === active && !fromDrag)) return;
            const width = viewport.clientWidth;
            const animate = !reducedMotion.matches && width > 0 && !document.documentElement.classList.contains("theme-switching");
            const offset = animate ? position() : 0;
            animation?.cancel();
            const changed = active !== target;
            active = target;
            paintSelection(changed);
            if (!animate) return;

            const destination = -active * width;
            const distance = offset - destination;
            // Let the card settle with the velocity it had when the pointer was released.
            const frames = Array.from({ length: 25 }, (_, frame) => {
                const time = frame * .018;
                const remaining = frame === 24 ? 0 : (distance + (velocity + 19 * distance) * time) * Math.exp(-19 * time);
                return { transform: `translateX(${destination + remaining}px)` };
            });
            animation = track.animate(frames, { duration: 432 });
        }

        function syncSlides() {
            const count = track.childElementCount;
            const multiple = count > 1;
            active = Math.min(active, Math.max(0, count - 1));
            animation?.cancel();
            controls.hidden = !multiple;
            gallery.toggleAttribute("data-carousel-multiple", multiple);
            viewport.tabIndex = multiple ? 0 : -1;
            if (dots.childElementCount !== count) {
                dots.replaceChildren(...Array.from({ length: count }, (_, index) => {
                    const dot = document.createElement("button");
                    dot.type = "button";
                    dot.setAttribute("aria-label", `Vis bilde ${index + 1} av ${count}`);
                    dot.addEventListener("click", () => select(index));
                    return dot;
                }));
            }
            status.textContent = "";
            paintSelection();
        }

        gallery.setAttribute("data-carousel-ready", "");
        syncSlides();
        if (livePreview) new MutationObserver(syncSlides).observe(track, { childList: true });
        previous.addEventListener("click", () => select(active - 1));
        next.addEventListener("click", () => select(active + 1));
        viewport.addEventListener("keydown", (event) => {
            const targets = { ArrowLeft: active - 1, ArrowRight: active + 1, Home: 0, End: track.childElementCount - 1 };
            if (!Object.hasOwn(targets, event.key) || track.childElementCount < 2) return;
            event.preventDefault();
            select(targets[event.key]);
        });

        viewport.addEventListener("pointerdown", (event) => {
            if (drag || !event.isPrimary || event.button !== 0 || track.childElementCount < 2) return;
            drag = { id: event.pointerId, x: event.clientX, y: event.clientY, start: null, samples: [] };
            viewport.setPointerCapture(event.pointerId);
        });

        viewport.addEventListener("pointermove", (event) => {
            if (drag?.id !== event.pointerId) return;
            const delta = event.clientX - drag.x;
            if (drag.start === null) {
                const vertical = Math.abs(event.clientY - drag.y);
                if (vertical > 8 && vertical > Math.abs(delta)) {
                    drag = null;
                    viewport.releasePointerCapture(event.pointerId);
                    return;
                }
                if (Math.abs(delta) < 8) return;
                drag.start = position();
                animation?.cancel();
                gallery.setAttribute("data-carousel-dragging", "");
            }

            const width = viewport.clientWidth;
            const edge = -(track.childElementCount - 1) * width;
            const intended = drag.start + delta;
            const limit = Math.min(0, Math.max(edge, intended));
            const excess = intended - limit;
            const length = Math.max(1, width * .35);
            const offset = limit + excess * .45 / (1 + Math.abs(excess) / length);
            const samples = drag.samples;
            while (samples.length && event.timeStamp - samples[0].time > 90) samples.shift();
            samples.push({ offset, time: event.timeStamp });
            if (reducedMotion.matches) return;
            track.style.setProperty("--carousel-position", `${offset}px`);
            track.style.setProperty("--carousel-tilt", `${Math.max(-5, Math.min(5, delta * .028))}deg`);
            track.style.setProperty("--carousel-scale", ".965");
        });

        function finishDrag(event) {
            if (drag?.id !== event.pointerId || (event.type === "lostpointercapture" && event.target !== viewport)) return;
            const gesture = drag;
            drag = null;
            if (gesture.start === null) return;
            const delta = event.clientX - gesture.x;
            const first = gesture.samples[0];
            const last = gesture.samples.at(-1);
            const elapsed = event.timeStamp - first.time;
            const velocity = elapsed > 0 && elapsed <= 120 ? Math.max(-1400, Math.min(1400, (last.offset - first.offset) * 1000 / elapsed)) : 0;
            const threshold = Math.min(80, viewport.clientWidth * .2);
            const commit = event.type === "pointerup" && (Math.abs(delta) > threshold || (Math.abs(delta) >= 15 && Math.abs(velocity) > 520));
            gallery.removeAttribute("data-carousel-dragging");
            track.style.removeProperty("--carousel-tilt");
            track.style.removeProperty("--carousel-scale");
            select(commit ? active - Math.sign(delta) : active, velocity, true);
        }

        for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
            viewport.addEventListener(type, finishDrag);
        }
    }
})();
