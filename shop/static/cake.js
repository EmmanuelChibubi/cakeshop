// Procedural 3D cake: no model files needed. mountCake(el, cfg) -> build(cfg)
function mountCake(el, cfg) {
  const W = el.clientWidth, H = el.clientHeight, s = new THREE.Scene();
  const cam = new THREE.PerspectiveCamera(40, W / H, .1, 50);
  cam.position.set(0, 3.2, 8.5); cam.lookAt(0, 1.3, 0);
  const r = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  r.setSize(W, H); r.setPixelRatio(Math.min(devicePixelRatio, 2)); el.appendChild(r.domElement);
  s.add(new THREE.AmbientLight(0xffffff, .75));
  const l = new THREE.DirectionalLight(0xffffff, .8); l.position.set(4, 8, 5); s.add(l);
  const m = c => new THREE.MeshStandardMaterial({ color: c, roughness: .55 });
  const plate = new THREE.Mesh(new THREE.CylinderGeometry(2.7, 2.7, .12, 48), m(0xf5efe6)); plate.position.y = -.06; s.add(plate);
  const g = new THREE.Group(); s.add(g);
  function build(c) {
    while (g.children.length) g.remove(g.children[0]);
    let y = 0, rad = 2;
    for (let i = 0; i < c.tiers; i++, rad -= .6) {
      const sp = new THREE.Mesh(new THREE.CylinderGeometry(rad, rad, .9, 48), m(c.sponge)); sp.position.y = y + .45; g.add(sp);
      const fr = new THREE.Mesh(new THREE.CylinderGeometry(rad + .06, rad + .06, .2, 48), m(c.frosting)); fr.position.y = y + .95; g.add(fr);
      y += 1.05;
    }

    rad += .6; const top = y, n = 8, rr = Math.max(rad - .35, .3);
    if (c.topper === "berries" || c.topper === "flowers")
      for (let k = 0; k < n; k++) {
        const a = k / n * Math.PI * 2, b = new THREE.Mesh(new THREE.SphereGeometry(c.topper === "berries" ? .17 : .22, 16, 16), m(c.topper === "berries" ? 0xc2185b : 0xff8fb1));
        b.position.set(Math.cos(a) * rr, top + .1, Math.sin(a) * rr); g.add(b);
      }
    if (c.topper === "candles")
      for (let k = 0; k < 5; k++) {
        const a = k / 5 * Math.PI * 2, x = Math.cos(a) * rr * .6, z = Math.sin(a) * rr * .6;
        const cd = new THREE.Mesh(new THREE.CylinderGeometry(.06, .06, .55, 12), m(0x6ec6ff)); cd.position.set(x, top + .35, z); g.add(cd);
        const f = new THREE.Mesh(new THREE.SphereGeometry(.09, 12, 12), new THREE.MeshBasicMaterial({ color: 0xffc933 })); f.position.set(x, top + .72, z); g.add(f);
      }
  }
  build(cfg);
  let drag = false, px = 0;
  r.domElement.addEventListener("pointerdown", e => { drag = true; px = e.clientX; });
  addEventListener("pointerup", () => drag = false);
  addEventListener("pointermove", e => { if (drag) { g.rotation.y += (e.clientX - px) * .01; px = e.clientX; } });
  (function loop() { if (!drag) g.rotation.y += .004; r.render(s, cam); requestAnimationFrame(loop); })();
  addEventListener("resize", () => { const w = el.clientWidth; r.setSize(w, el.clientHeight); cam.aspect = w / el.clientHeight; cam.updateProjectionMatrix(); });
  return build;
}

