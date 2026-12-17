const fs = require('fs');
const path = require('path');

const www = path.join(__dirname, '..', 'www');
let html = fs.readFileSync(path.join(www, 'index.html'), 'utf8');

function reescribirUrlsCss(css, href) {
  const dirRel = path.posix.dirname(href.replace(/\\/g, '/'));
  const prefijo = dirRel && dirRel !== '.' ? `www/${dirRel}/` : 'www/';
  return css.replace(/url\((['"]?)(images\/[^'")]+)\1\)/g, (_, q, rel) => `url(${q}${prefijo}${rel}${q})`);
}

function reescribirRutasImg(contenido) {
  return contenido
    .replace(/src="img\//g, 'src="www/img/')
    .replace(/src='img\//g, "src='www/img/")
    .replace(/(["'])img\/([a-zA-Z0-9._-]+\.(?:png|jpe?g|svg|webp))/g, '$1www/img/$2');
}

html = reescribirRutasImg(html);
html = html.replace(/<link rel="stylesheet" href="([^"]+)">/g, (_, href) => {
  const css = fs.readFileSync(path.join(www, href), 'utf8');
  return `<style>\n${reescribirUrlsCss(css, href)}\n</style>`;
});
html = html.replace(/<script src="([^"]+)"><\/script>/g, (m, src) => {
  if (/^https?:\/\//i.test(src)) return m;
  const js = reescribirRutasImg(fs.readFileSync(path.join(www, src), 'utf8'));
  return `<script>\n${js}\n</script>`;
});

const out = path.join(__dirname, '..', 'UniX-Driver.html');
fs.writeFileSync(out, html, 'utf8');
console.log('Generado', out, Math.round(html.length / 1024), 'KB');
