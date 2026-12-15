(function initScrollEffects() {
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const revealItems = [...document.querySelectorAll("[data-scroll-reveal]")];
  if (!revealItems.length) return;

  if (reducedMotion || !("IntersectionObserver" in window)) {
    revealItems.forEach(item => item.classList.add("is-visible"));
    return;
  }

  document.documentElement.classList.add("scroll-reveal-ready");
  revealItems.forEach((item, index) => {
    item.style.setProperty("--reveal-delay", `${Math.min(index * 70, 210)}ms`);
  });

  const observer = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (!entry.isIntersecting) return;
      entry.target.classList.add("is-visible");
      observer.unobserve(entry.target);
    });
  }, { threshold: .14, rootMargin: "0px 0px -8% 0px" });

  revealItems.forEach(item => observer.observe(item));

  const parallaxHero = document.querySelector("[data-scroll-parallax]");
  if (parallaxHero) {
    let ticking = false;
    function updateParallax() {
      const shift = Math.min(window.scrollY * .08, 32);
      parallaxHero.style.setProperty("--hero-scroll-shift", `${shift}px`);
      ticking = false;
    }
    addEventListener("scroll", () => {
      if (!ticking) {
        requestAnimationFrame(updateParallax);
        ticking = true;
      }
    }, { passive: true });
  }
})();
