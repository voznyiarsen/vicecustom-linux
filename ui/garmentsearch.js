// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
'use strict';
// The clothes picker's search (the wardrobe editor, ui/app.js w3ePicker): forgiving, so "fishnets" finds "Fishnet
// Tights (Black)" and "Fishnet leggings" (1.52.0). A query matches a garment when every word of it matches one of the
// garment's texts (its name in the page's language and in English, its colour, its category), in any order:
//  - case and accents don't count ("Bérets" is "berets"), and neither does punctuation ("t-shirt" is "t shirt");
//  - plurals and simple stems match their word ("fishnets" fishnet, "trousers" trouser, "jeans" jean, "dresses" dress);
//  - a word may be the start of a word ("sneak" sneakers), or, from 3 letters, any part of one ("shirt" in "t-shirt",
//    "stiefel" in "Wanderstiefel"; Chinese, Japanese and Korean have no spaces, so any length there);
//  - a few English words people use for the same thing count as the same (trousers and pants, grey and gray).
// compile(query) gives {words, test(texts or prep(texts))}: test answers a score, 0 for no match (3 a whole word, 2 the start of one,
// 1 a part of one, summed over the query's words), so better matches can come first. Runs in the page and in Node
// (tests/test_garment_search.py).
(() => {
  const FOLD = {'ß': 'ss', 'æ': 'ae', 'œ': 'oe', 'ø': 'o', 'ł': 'l', 'đ': 'd', 'ð': 'd', 'þ': 'th', 'ı': 'i'};
  const CJK = /[぀-ヿ㐀-鿿가-힯豈-﫿]/;
  // the same thing in other words (English: the game writes American English, Save Garage's own names British)
  const SAME = [['trouser', 'pant', 'slack'], ['sneaker', 'trainer'], ['sweater', 'jumper', 'pullover'], ['grey', 'gray'],
    ['colour', 'color'], ['glass', 'spec', 'shade', 'sunglass'], ['tee', 'tshirt', 't shirt'], ['hoodie', 'hoody'],
    ['vest', 'gilet', 'waistcoat'], ['jewellery', 'jewelry'], ['armour', 'armor'], ['beanie', 'toque'], ['purse', 'handbag'],
    ['underwear', 'undie', 'brief', 'boxer', 'knicker'], ['swimsuit', 'swimwear', 'bikini'], ['legging', 'tight']];
  const ALT = new Map();
  for (const g of SAME) for (const w of g) ALT.set(w, g);

  // lower case, no accents, letters and digits only (others become spaces), one space between words
  function fold(s) {
    return String(s ?? '').toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '')
      .replace(/[ßæœøłđðþı]/g, c => FOLD[c]).replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
  }
  // a word's plain forms: itself and its singular (English and the Romance languages' plural endings)
  function stems(w) {
    const out = [w];
    const add = x => { if (x.length >= 3 && !out.includes(x)) out.push(x); };
    if (w.length > 3 && w.endsWith('s') && !/(ss|us|is)$/.test(w)) {
      add(w.slice(0, -1));                                   // boots boot, fishnets fishnet, jeans jean
      if (/ies$/.test(w)) add(w.slice(0, -3) + 'y');          // panties panty
      if (/(ches|shes|xes|zes|sses)$/.test(w)) add(w.slice(0, -2));   // watches watch, dresses dress
      if (/ves$/.test(w)) add(w.slice(0, -3) + 'f');          // scarves scarf
      if (/[^aeiou]es$/.test(w)) add(w.slice(0, -2));         // pantalones pantalon
    }
    for (const x of [...out]) for (const y of ALT.get(x) || []) add(y.replace(/ /g, ''));
    return out;
  }
  const words = s => fold(s).split(' ').filter(Boolean);

  // the score of one query word in a text: 3 a whole word, 2 the start of one, 1 a part (3 letters or more, or CJK)
  function score1(forms, hay) {
    let best = 0;
    for (const f of forms) {
      if (hay.stems.has(f)) return 3;
      if (best < 2 && hay.words.some(w => w.startsWith(f))) best = 2;
      if (!best && (f.length >= 3 || CJK.test(f)) && hay.squash.includes(f)) best = 1;
    }
    return best;
  }
  // a garment's texts made ready to search (kept with the garment, so a search doesn't fold them again)
  function prep(texts) {
    const all = fold((Array.isArray(texts) ? texts : [texts]).filter(Boolean).join(' '));
    const ws = all.split(' ').filter(Boolean);
    return {words: ws, stems: new Set(ws.flatMap(stems)), squash: all.replace(/ /g, ''), prepped: true};
  }
  function compile(query) {
    const qs = words(String(query ?? '').replace(/^\s*0x/i, ''));
    const forms = qs.map(stems);
    return {
      words: qs,
      test(texts) {
        if (!qs.length) return 1;
        const hay = texts?.prepped ? texts : prep(texts);
        let sum = 0;
        for (const f of forms) { const s = score1(f, hay); if (!s) return 0; sum += s; }
        return sum;
      }};
  }
  const api = {fold, stems, words, prep, compile};
  if (typeof window !== 'undefined') window.SGSearch = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
