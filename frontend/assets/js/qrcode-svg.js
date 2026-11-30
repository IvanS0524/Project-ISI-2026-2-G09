(function (global) {
  'use strict';

  /* ============================================================================
     UniX Driver · Generador de Códigos QR SVG (ISO/IEC 18004, Nivel M, Byte)
     Sin dependencias externas · Compatible con GitHub Pages y cualquier navegador
     ============================================================================ */

  var EXP = new Array(256);
  var LOG = new Array(256);
  (function initGF() {
    var x = 1;
    for (var i = 0; i < 255; i++) {
      EXP[i] = x;
      LOG[x] = i;
      x <<= 1;
      if (x & 0x100) x ^= 0x11d;
    }
    EXP[255] = EXP[0];
  })();

  function gfMul(a, b) {
    if (a === 0 || b === 0) return 0;
    return EXP[(LOG[a] + LOG[b]) % 255];
  }

  function rsGeneratorPoly(ecLen) {
    var poly = [1];
    for (var i = 0; i < ecLen; i++) {
      var next = new Array(poly.length + 1).fill(0);
      var factor = EXP[i];
      for (var j = 0; j < poly.length; j++) {
        next[j] ^= poly[j];
        next[j + 1] ^= gfMul(poly[j], factor);
      }
      poly = next;
    }
    return poly;
  }

  function rsComputeEC(data, ecLen) {
    var gen = rsGeneratorPoly(ecLen);
    var res = data.slice();
    for (var i = 0; i < ecLen; i++) res.push(0);
    for (var k = 0; k < data.length; k++) {
      var coef = res[k];
      if (coef !== 0) {
        for (var j = 0; j < gen.length; j++) {
          res[k + j] ^= gfMul(gen[j], coef);
        }
      }
    }
    return res.slice(data.length);
  }

  // Especificación Nivel M (EC Level = 0b00) para versiones 1 a 10
  var VERSIONS_M = [
    null,
    { blocks: [[1, 16, 10]], align: [] },
    { blocks: [[1, 28, 16]], align: [6, 18] },
    { blocks: [[1, 44, 26]], align: [6, 22] },
    { blocks: [[2, 32, 18]], align: [6, 26] },
    { blocks: [[2, 43, 24]], align: [6, 30] },
    { blocks: [[4, 27, 16]], align: [6, 34] },
    { blocks: [[4, 31, 18]], align: [6, 22, 38] },
    { blocks: [[2, 38, 22], [2, 39, 22]], align: [6, 24, 42] },
    { blocks: [[3, 36, 22], [2, 37, 22]], align: [6, 26, 46] },
    { blocks: [[4, 43, 26], [1, 44, 26]], align: [6, 28, 50] }
  ];

  function toUtf8Bytes(str) {
    if (typeof TextEncoder !== 'undefined') {
      return Array.from(new TextEncoder().encode(String(str)));
    }
    var out = [];
    var s = unescape(encodeURIComponent(String(str)));
    for (var i = 0; i < s.length; i++) out.push(s.charCodeAt(i));
    return out;
  }

  function totalDataBytes(spec) {
    var sum = 0;
    for (var i = 0; i < spec.blocks.length; i++) {
      sum += spec.blocks[i][0] * spec.blocks[i][1];
    }
    return sum;
  }

  function selectVersion(byteLen) {
    for (var v = 1; v < VERSIONS_M.length; v++) {
      var cap = totalDataBytes(VERSIONS_M[v]);
      var headerBits = v >= 10 ? 20 : 12; // 4 bits modo + 8/16 bits longitud
      var neededBytes = Math.ceil((headerBits + byteLen * 8) / 8);
      if (neededBytes <= cap) return v;
    }
    throw new Error('Texto demasiado largo para el generador QR (máximo versión 10 Nivel M).');
  }

  function encodeDataCodewords(bytes, version, capBytes) {
    var bits = [];
    function pushBits(val, len) {
      for (var i = len - 1; i >= 0; i--) bits.push((val >>> i) & 1);
    }

    pushBits(0x4, 4); // Modo Byte (0100)
    pushBits(bytes.length, version >= 10 ? 16 : 8);
    for (var i = 0; i < bytes.length; i++) pushBits(bytes[i], 8);

    var maxBits = capBytes * 8;
    var term = Math.min(4, maxBits - bits.length);
    for (var t = 0; t < term; t++) bits.push(0);
    while (bits.length % 8 !== 0) bits.push(0);

    var codewords = [];
    for (var k = 0; k < bits.length; k += 8) {
      var b = 0;
      for (var j = 0; j < 8; j++) b = (b << 1) | bits[k + j];
      codewords.push(b);
    }

    var pad = [0xec, 0x11];
    var pi = 0;
    while (codewords.length < capBytes) {
      codewords.push(pad[pi % 2]);
      pi++;
    }
    return codewords;
  }

  function interleaveBlocks(codewords, spec) {
    var dataBlocks = [];
    var ecBlocks = [];
    var offset = 0;
    var maxDataLen = 0;
    var ecLen = spec.blocks[0][2];

    for (var g = 0; g < spec.blocks.length; g++) {
      var count = spec.blocks[g][0];
      var dLen = spec.blocks[g][1];
      for (var c = 0; c < count; c++) {
        var blk = codewords.slice(offset, offset + dLen);
        offset += dLen;
        dataBlocks.push(blk);
        ecBlocks.push(rsComputeEC(blk, ecLen));
        if (dLen > maxDataLen) maxDataLen = dLen;
      }
    }

    var out = [];
    for (var i = 0; i < maxDataLen; i++) {
      for (var b = 0; b < dataBlocks.length; b++) {
        if (i < dataBlocks[b].length) out.push(dataBlocks[b][i]);
      }
    }
    for (var e = 0; e < ecLen; e++) {
      for (var b2 = 0; b2 < ecBlocks.length; b2++) {
        out.push(ecBlocks[b2][e]);
      }
    }
    return out;
  }

  function createMatrix(size) {
    var modules = new Array(size);
    var isFunction = new Array(size);
    for (var r = 0; r < size; r++) {
      modules[r] = new Array(size).fill(false);
      isFunction[r] = new Array(size).fill(false);
    }
    return { size: size, modules: modules, isFunction: isFunction };
  }

  function setFn(mat, r, c, dark) {
    mat.modules[r][c] = !!dark;
    mat.isFunction[r][c] = true;
  }

  function drawFinder(mat, top, left) {
    for (var r = -1; r <= 7; r++) {
      for (var c = -1; c <= 7; c++) {
        var rr = top + r;
        var cc = left + c;
        if (rr < 0 || rr >= mat.size || cc < 0 || cc >= mat.size) continue;
        var inSep = r === -1 || r === 7 || c === -1 || c === 7;
        var inOuter = r === 0 || r === 6 || c === 0 || c === 6;
        var inInner = r >= 2 && r <= 4 && c >= 2 && c <= 4;
        setFn(mat, rr, cc, !inSep && (inOuter || inInner));
      }
    }
  }

  function drawAlignment(mat, cr, cc) {
    for (var r = -2; r <= 2; r++) {
      for (var c = -2; c <= 2; c++) {
        var dark = Math.max(Math.abs(r), Math.abs(c)) !== 1;
        setFn(mat, cr + r, cc + c, dark);
      }
    }
  }

  function setupFunctionPatterns(mat, version, alignCoords) {
    var n = mat.size;
    drawFinder(mat, 0, 0);
    drawFinder(mat, 0, n - 7);
    drawFinder(mat, n - 7, 0);

    // Timing patterns
    for (var i = 8; i < n - 8; i++) {
      var dark = i % 2 === 0;
      setFn(mat, 6, i, dark);
      setFn(mat, i, 6, dark);
    }

    // Alignment patterns
    for (var a = 0; a < alignCoords.length; a++) {
      for (var b = 0; b < alignCoords.length; b++) {
        var r = alignCoords[a];
        var c = alignCoords[b];
        if (mat.isFunction[r][c]) continue;
        drawAlignment(mat, r, c);
      }
    }

    // Dark module
    setFn(mat, n - 8, 8, true);

    // Reservar formato (se escribe tras evaluar máscara)
    for (var k = 0; k <= 8; k++) {
      if (k !== 6) {
        if (!mat.isFunction[8][k]) setFn(mat, 8, k, false);
        if (!mat.isFunction[k][8]) setFn(mat, k, 8, false);
      }
    }
    for (var k2 = 0; k2 < 8; k2++) {
      if (!mat.isFunction[8][n - 1 - k2]) setFn(mat, 8, n - 1 - k2, false);
    }
    for (var k3 = 0; k3 < 7; k3++) {
      if (!mat.isFunction[n - 1 - k3][8]) setFn(mat, n - 1 - k3, 8, false);
    }

    // Información de versión (para versiones >= 7)
    if (version >= 7) {
      var rem = version;
      for (var bit = 0; bit < 12; bit++) rem = (rem << 1) ^ ((rem >>> 11) * 0x1f25);
      var bits = (version << 12) | rem;
      for (var i2 = 0; i2 < 18; i2++) {
        var d = ((bits >>> i2) & 1) === 1;
        var row = Math.floor(i2 / 3);
        var col = (i2 % 3) + n - 11;
        setFn(mat, row, col, d);
        setFn(mat, col, row, d);
      }
    }
  }

  function placeCodewords(mat, codewords) {
    var n = mat.size;
    var bitIdx = 0;
    var totalBits = codewords.length * 8;
    var up = true;

    for (var right = n - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      for (var step = 0; step < n; step++) {
        var r = up ? (n - 1 - step) : step;
        for (var dx = 0; dx < 2; dx++) {
          var c = right - dx;
          if (!mat.isFunction[r][c]) {
            var dark = false;
            if (bitIdx < totalBits) {
              dark = ((codewords[bitIdx >>> 3] >>> (7 - (bitIdx & 7))) & 1) === 1;
              bitIdx++;
            }
            mat.modules[r][c] = dark;
          }
        }
      }
      up = !up;
    }
  }

  function maskBit(mask, r, c) {
    switch (mask) {
      case 0: return ((r + c) % 2) === 0;
      case 1: return (r % 2) === 0;
      case 2: return (c % 3) === 0;
      case 3: return ((r + c) % 3) === 0;
      case 4: return ((Math.floor(r / 2) + Math.floor(c / 3)) % 2) === 0;
      case 5: return ((r * c) % 2 + (r * c) % 3) === 0;
      case 6: return (((r * c) % 2 + (r * c) % 3) % 2) === 0;
      case 7: return (((r + c) % 2 + (r * c) % 3) % 2) === 0;
      default: return false;
    }
  }

  function applyMask(mat, mask) {
    var n = mat.size;
    for (var r = 0; r < n; r++) {
      for (var c = 0; c < n; c++) {
        if (!mat.isFunction[r][c] && maskBit(mask, r, c)) {
          mat.modules[r][c] = !mat.modules[r][c];
        }
      }
    }
  }

  function drawFormatInfo(mat, mask) {
    // EC Level M = 00 -> data = (0 << 3) | mask = mask
    var data = mask & 7;
    var rem = data;
    for (var i = 0; i < 10; i++) rem = (rem << 1) ^ ((rem >>> 9) * 0x537);
    var bits = ((data << 10) | rem) ^ 0x5412;
    var n = mat.size;

    for (var b = 0; b <= 5; b++) setFn(mat, 8, b, ((bits >>> b) & 1) === 1);
    setFn(mat, 8, 7, ((bits >>> 6) & 1) === 1);
    setFn(mat, 8, 8, ((bits >>> 7) & 1) === 1);
    setFn(mat, 7, 8, ((bits >>> 8) & 1) === 1);
    for (var b2 = 9; b2 < 15; b2++) setFn(mat, 14 - b2, 8, ((bits >>> b2) & 1) === 1);

    for (var b3 = 0; b3 < 8; b3++) setFn(mat, 8, n - 1 - b3, ((bits >>> b3) & 1) === 1);
    for (var b4 = 8; b4 < 15; b4++) setFn(mat, n - 15 + b4, 8, ((bits >>> b4) & 1) === 1);
  }

  function penaltyLine(line) {
    var pen = 0;
    var runColor = line[0];
    var runLen = 1;
    for (var i = 1; i < line.length; i++) {
      if (line[i] === runColor) {
        runLen++;
      } else {
        if (runLen >= 5) pen += 3 + (runLen - 5);
        runColor = line[i];
        runLen = 1;
      }
    }
    if (runLen >= 5) pen += 3 + (runLen - 5);

    // Patrón 1:1:3:1:1 con 4 blancos antes o después
    var n = line.length;
    for (var j = 0; j <= n - 11; j++) {
      var p1 = line[j] && !line[j + 1] && line[j + 2] && line[j + 3] && line[j + 4] && !line[j + 5] && line[j + 6];
      if (p1) {
        var whiteAfter = !line[j + 7] && !line[j + 8] && !line[j + 9] && !line[j + 10];
        if (whiteAfter) pen += 40;
      }
      var p2 = !line[j] && !line[j + 1] && !line[j + 2] && !line[j + 3] && line[j + 4] && !line[j + 5] && line[j + 6] && line[j + 7] && line[j + 8] && !line[j + 9] && line[j + 10];
      if (p2) pen += 40;
    }
    return pen;
  }

  function evaluatePenalty(mat) {
    var n = mat.size;
    var pen = 0;
    var darkCount = 0;

    for (var r = 0; r < n; r++) {
      pen += penaltyLine(mat.modules[r]);
      var col = new Array(n);
      for (var c = 0; c < n; c++) {
        col[c] = mat.modules[c][r];
        if (mat.modules[r][c]) darkCount++;
      }
      pen += penaltyLine(col);
    }

    for (var r2 = 0; r2 < n - 1; r2++) {
      for (var c2 = 0; c2 < n - 1; c2++) {
        var v = mat.modules[r2][c2];
        if (v === mat.modules[r2][c2 + 1] && v === mat.modules[r2 + 1][c2] && v === mat.modules[r2 + 1][c2 + 1]) {
          pen += 3;
        }
      }
    }

    var pct = (darkCount * 100) / (n * n);
    var prev5 = Math.floor(pct / 5) * 5;
    var next5 = prev5 + 5;
    pen += Math.min(Math.abs(prev5 - 50), Math.abs(next5 - 50)) * 2;
    return pen;
  }

  function generateMatrix(text) {
    var bytes = toUtf8Bytes(text);
    var version = selectVersion(bytes.length);
    var spec = VERSIONS_M[version];
    var cap = totalDataBytes(spec);
    var dataCw = encodeDataCodewords(bytes, version, cap);
    var allCw = interleaveBlocks(dataCw, spec);

    var size = version * 4 + 17;
    var bestPenalty = Infinity;
    var bestMat = null;

    for (var mask = 0; mask < 8; mask++) {
      var mat = createMatrix(size);
      setupFunctionPatterns(mat, version, spec.align);
      placeCodewords(mat, allCw);
      applyMask(mat, mask);
      drawFormatInfo(mat, mask);
      var p = evaluatePenalty(mat);
      if (p < bestPenalty) {
        bestPenalty = p;
        bestMat = mat;
      }
    }
    return bestMat;
  }

  function toSVG(text, opts) {
    var o = opts || {};
    var margin = typeof o.margin === 'number' ? o.margin : 4;
    var darkColor = o.darkColor || '#0A2540';
    var lightColor = o.lightColor || '#FFFFFF';
    var label = o.ariaLabel || 'Código QR de descarga directa UniX Driver Android';

    var mat = generateMatrix(text);
    var n = mat.size;
    var vb = n + margin * 2;
    var paths = [];

    for (var r = 0; r < n; r++) {
      var c = 0;
      while (c < n) {
        if (mat.modules[r][c]) {
          var start = c;
          while (c < n && mat.modules[r][c]) c++;
          paths.push('M' + (start + margin) + ',' + (r + margin) + 'h' + (c - start) + 'v1h-' + (c - start) + 'z');
        } else {
          c++;
        }
      }
    }

    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + vb + ' ' + vb + '" role="img" aria-label="' +
      String(label).replace(/"/g, '&quot;') + '" shape-rendering="crispEdges">' +
      '<rect width="' + vb + '" height="' + vb + '" fill="' + lightColor + '"/>' +
      '<path d="' + paths.join('') + '" fill="' + darkColor + '"/>' +
      '</svg>';
  }

  global.UnixQR = {
    toSVG: toSVG,
    generateMatrix: generateMatrix
  };
})(typeof window !== 'undefined' ? window : globalThis);
