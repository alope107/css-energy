// Flags (light at 800x600, then dark, reduced motion, print), viewport and container numbers, progress().
module.exports = {
  page: 'pages/media.html',
  async check(t) {
    const read = () => t.eval(() => {
      const r = getComputedStyle(document.documentElement), g = p => r.getPropertyValue(p).trim();
      const inn = getComputedStyle(document.getElementById('in'));
      return { dark: g('--media-dark'), light: g('--media-light'), md: g('--media-md'), lg: g('--media-lg'), sm: g('--media-sm'),
        rm: g('--media-reduced-motion'), print: g('--media-print'), landscape: g('--media-landscape'),
        vw: +g('--viewport-width'), vh: +g('--viewport-height'), aspect: +g('--viewport-aspect'), res: g('--resolution'),
        cw: +inn.getPropertyValue('--container-width'), ch: +inn.getPropertyValue('--container-height'),
        pad: getComputedStyle(document.getElementById('pad')).paddingTop, q: getComputedStyle(document.getElementById('q')).color };
    });
    let r = await read();
    t.ok('light flags', r.dark === '0' && r.light === '1' && r.landscape === '1', `dark ${r.dark} light ${r.light} landscape ${r.landscape}`);
    t.ok('breakpoints at 800px', r.sm === '1' && r.md === '1' && r.lg === '0', `sm ${r.sm} md ${r.md} lg ${r.lg}`);
    t.ok('flag in calc', r.pad === '11px', r.pad);
    t.ok('viewport numbers', Math.abs(r.vw - 800) < 0.01 && Math.abs(r.vh - 600) < 0.01 && Math.abs(r.aspect - 800 / 600) < 1e-4, `${r.vw} × ${r.vh}, aspect ${r.aspect}`);
    t.ok('container numbers', Math.abs(r.cw - 300) < 0.01 && Math.abs(r.ch - 200) < 0.01, `${r.cw} × ${r.ch}`);
    t.ok('resolution', r.res === '1', r.res);
    await t.page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' });
    r = await read();
    t.ok('dark flags', r.dark === '1' && r.light === '0' && r.rm === '1', `dark ${r.dark} light ${r.light} reduced-motion ${r.rm}`);
    t.ok('flag in style query', r.q === 'rgb(1, 2, 3)', r.q);
    await t.page.emulateMedia({ media: 'print' });
    r = await read();
    t.ok('print flag', r.print === '1', r.print);
    await t.page.setViewportSize({ width: 1100, height: 600 });
    await t.page.emulateMedia({ media: 'screen' });
    r = await read();
    t.ok('resize', r.lg === '1' && Math.abs(r.vw - 1100) < 0.01, `lg ${r.lg}, width ${r.vw}`);
  },
};
