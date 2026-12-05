(() => {
    const get = (id) => document.getElementById(id);
    const app = get("app-preview");
    const mount = get("app-mount");
    const fullApp = get("full-app");
    const expand = get("expand-app");
    const close = get("close-app");
    const onboarding = get("onboarding");
    const start = get("open-onboarding");
    const stage = get("swipe-stage");
    const cards = [...stage.querySelectorAll(".swipe-card")];
    const controls = get("swipe-controls");
    const pass = get("pass-profile");
    const like = get("like-profile");
    const match = get("match-overlay");
    const continueDeck = get("continue-deck");
    const reset = get("reset-deck");
    const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
    let returnFocus = expand;
    let matchFocus = like;
    let position = 0;
    let likes = 0;
    let swipe = null;
    let releaseMotion = null;
    let swipeNeedsTap = false;

    function showPosition() {
        const card = cards[position];
        const count = get("swipe-count");
        for (const profile of cards) {
            profile.hidden = profile !== card;
            profile.tabIndex = profile === card ? 0 : -1;
        }
        stage.toggleAttribute("data-has-next", position + 1 < cards.length);
        count.textContent = `${Math.min(position + 1, cards.length)} / ${cards.length}`;
        count.setAttribute("aria-label", card ? `Profil ${position + 1} av ${cards.length}` : `${cards.length} profiler sett`);
        controls.hidden = !card;
        get("deck-end").hidden = Boolean(card);
        if (!card) {
            get("deck-result").textContent = likes === 1 ? "Du fikk én demomatch." : `Du fikk ${likes} demomatcher.`;
        }
    }

    function advance(direction, focused) {
        position += 1;
        showPosition();
        const card = cards[position];
        if (!card) {
            reset.focus({ preventScroll: true });
            return;
        }

        const action = direction === "like" ? "Matchet" : "Hoppet over";
        get("swipe-announcement").textContent = `${action}. Neste profil er ${card.dataset.name}.`;
        if (focused === pass || focused === like) focused.focus({ preventScroll: true });
        else card.focus({ preventScroll: true });

        if (!reducedMotion.matches) {
            card.animate(
                [{ translate: "1.5rem 0", scale: .97, opacity: 0 }, { translate: "0 0", scale: 1, opacity: 1 }],
                { duration: 200, easing: "ease-out" }
            );
        }
    }

    function choose(direction) {
        const card = cards[position];
        if (!card || !match.hidden || releaseMotion?.direction) return;
        const focused = document.activeElement;
        clearSwipe();
        cancelRelease();
        if (direction === "pass") {
            advance(direction, focused);
            return;
        }

        likes += 1;
        matchFocus = focused;
        get("match-note").textContent = `Du og ${card.dataset.name} matchet i demoen.`;
        continueDeck.textContent = position + 1 < cards.length ? "Fortsett å sveipe" : "Se resultatet";
        card.inert = true;
        pass.disabled = true;
        like.disabled = true;
        match.hidden = false;
        continueDeck.focus({ preventScroll: true });
    }

    function continueAfterMatch() {
        if (match.hidden) return;
        cards[position].inert = false;
        match.hidden = true;
        pass.disabled = false;
        like.disabled = false;
        advance("like", matchFocus);
    }

    function bindPreviewButton(button, activate) {
        let touchStart = null;
        let handledPointer = null;
        button.addEventListener("pointerdown", (event) => {
            handledPointer = null;
            touchStart = swipeNeedsTap && event.pointerType === "touch" && event.isPrimary ? event : null;
        });
        button.addEventListener("pointercancel", () => { touchStart = null; });
        button.addEventListener("pointerup", (event) => {
            if (touchStart?.pointerId !== event.pointerId) return;
            const distance = Math.hypot(event.clientX - touchStart.clientX, event.clientY - touchStart.clientY);
            touchStart = null;
            if (distance > 10 || !button.contains(document.elementFromPoint(event.clientX, event.clientY))) return;

            // A touch browser can suppress the native click immediately after a swipe.
            handledPointer = event.pointerId;
            swipeNeedsTap = false;
            activate();
        });
        button.addEventListener("click", (event) => {
            if (event.detail && handledPointer !== null && (event.pointerId ?? handledPointer) === handledPointer) return;
            swipeNeedsTap = false;
            activate();
        });
    }

    bindPreviewButton(pass, () => choose("pass"));
    bindPreviewButton(like, () => choose("like"));
    bindPreviewButton(continueDeck, continueAfterMatch);
    match.addEventListener("keydown", (event) => {
        if (event.key !== "Escape") return;
        event.preventDefault();
        continueAfterMatch();
    });
    bindPreviewButton(reset, () => {
        position = 0;
        likes = 0;
        get("swipe-announcement").textContent = "";
        showPosition();
        cards[0].focus({ preventScroll: true });
    });
    stage.addEventListener("keydown", (event) => {
        if (!event.target.matches(".swipe-card") || !["ArrowLeft", "ArrowRight"].includes(event.key)) return;
        event.preventDefault();
        choose(event.key === "ArrowRight" ? "like" : "pass");
    });

    function clearSwipe() {
        if (!swipe) return;
        const { card, id, type } = swipe;
        swipe = null;
        if (type !== "touch" && card.hasPointerCapture(id)) card.releasePointerCapture(id);
        card.removeAttribute("data-dragging");
        card.removeAttribute("data-drag-direction");
        card.style.removeProperty("transform");
    }

    function cancelRelease() {
        releaseMotion?.animation.cancel();
        releaseMotion = null;
    }

    function cardTransform(offset) {
        const angle = Math.max(-8, Math.min(8, offset * .087));
        return `translateX(${offset}px) rotate(${angle}deg)`;
    }

    function trackSwipe(event) {
        const delta = (event.clientX - swipe.x) * .48;
        const edge = swipe.threshold * .48;
        const excess = Math.max(0, Math.abs(delta) - edge);
        const travel = swipe.width * .35;
        // Beyond the action threshold, each extra pixel moves the card less.
        const resisted = Math.abs(delta) - excess + excess / (1 + excess / travel);
        swipe.offset = swipe.entryX + Math.sign(delta) * resisted;

        const samples = swipe.samples;
        while (samples.length && event.timeStamp - samples[0].time > 80) samples.shift();
        samples.push({ offset: swipe.offset, time: event.timeStamp });
        const elapsed = event.timeStamp - samples[0].time;
        return elapsed > 0 ? (swipe.offset - samples[0].offset) * 1000 / elapsed : 0;
    }

    function releaseSwipe(velocity = 0, direction = null) {
        const { card, offset, width } = swipe;
        clearSwipe();
        if (reducedMotion.matches || (!offset && !velocity && !direction)) {
            if (direction) choose(direction);
            return;
        }

        const destination = direction ? (width + 32) * (direction === "like" ? 1 : -1) : 0;
        const duration = direction ? 320 : 500;
        const stiffness = direction ? 24 : 17;
        const distance = offset - destination;
        // Sample a critically damped spring using the card's displayed release velocity.
        const frames = Array.from({ length: 31 }, (_, frame) => {
            if (frame === 30) return { transform: cardTransform(destination) };
            const time = (frame / 30) * (duration / 1000);
            const displacement = (distance + (velocity + stiffness * distance) * time) * Math.exp(-stiffness * time);
            return { transform: cardTransform(destination + displacement) };
        });
        const animation = card.animate(frames, { duration, fill: "forwards" });
        releaseMotion = { animation, direction };
        animation.onfinish = () => {
            cancelRelease();
            if (direction) choose(direction);
        };
    }

    stage.addEventListener("pointerdown", (event) => {
        const card = cards[position];
        if (swipe || releaseMotion?.direction || !card?.contains(event.target) || !match.hidden ||
            !event.isPrimary || event.button !== 0) return;
        const entryX = releaseMotion ? new DOMMatrixReadOnly(getComputedStyle(card).transform).m41 : 0;
        cancelRelease();
        if (entryX) card.style.transform = cardTransform(entryX);
        const width = card.offsetWidth;
        swipe = {
            card, id: event.pointerId, type: event.pointerType, x: event.clientX, y: event.clientY,
            horizontal: false, entryX, offset: entryX, width, threshold: Math.min(80, width * .22),
            samples: [{ offset: entryX, time: event.timeStamp }],
        };
        if (event.pointerType !== "touch") card.setPointerCapture(event.pointerId);
    });
    stage.addEventListener("pointermove", (event) => {
        if (swipe?.id !== event.pointerId) return;
        const x = event.clientX - swipe.x;
        const y = event.clientY - swipe.y;
        const distance = Math.abs(x);

        if (!swipe.horizontal) {
            if (Math.abs(y) > 12 && Math.abs(y) > distance) {
                releaseSwipe();
                return;
            }
            if (distance < 12 || distance <= Math.abs(y)) return;
            swipe.horizontal = true;
        }

        const { card } = swipe;
        card.setAttribute("data-dragging", "");
        if (distance > 32) card.dataset.dragDirection = x > 0 ? "like" : "pass";
        else card.removeAttribute("data-drag-direction");
        trackSwipe(event);
        if (!reducedMotion.matches) card.style.transform = cardTransform(swipe.offset);
    });
    stage.addEventListener("pointerup", (event) => {
        if (swipe?.id !== event.pointerId) return;
        const { horizontal, threshold } = swipe;
        const x = event.clientX - swipe.x;
        const direction = horizontal && Math.abs(x) >= threshold ? (x > 0 ? "like" : "pass") : null;
        if (direction) swipeNeedsTap = event.pointerType === "touch";
        releaseSwipe(horizontal ? trackSwipe(event) : 0, direction);
    });
    for (const type of ["pointercancel", "lostpointercapture"]) {
        stage.addEventListener(type, (event) => {
            if (swipe?.id === event.pointerId) releaseSwipe();
        });
    }
    reducedMotion.addEventListener("change", () => {
        if (!reducedMotion.matches) return;
        swipe?.card.style.removeProperty("transform");
        releaseMotion?.animation.finish();
    });

    function openFullApp(trigger) {
        returnFocus = trigger;
        mount.style.minBlockSize = `${app.offsetHeight}px`;
        fullApp.append(app);
        expand.hidden = true;
        close.hidden = false;
        fullApp.showModal();
        close.focus();
    }

    bindPreviewButton(expand, () => openFullApp(expand));
    bindPreviewButton(close, () => fullApp.close());
    fullApp.addEventListener("close", () => {
        mount.append(app);
        mount.style.removeProperty("min-block-size");
        close.hidden = true;
        expand.hidden = false;
        returnFocus.focus({ preventScroll: true });
    });

    if (onboarding) {
        start.addEventListener("click", () => onboarding.showModal());
        get("onboarding-preview").addEventListener("click", () => {
            onboarding.close();
            openFullApp(start);
        });
        start.hidden = false;
    }
    showPosition();
    expand.hidden = false;
})();
