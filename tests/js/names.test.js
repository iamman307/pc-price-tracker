// Listing names: bundle labels, title/spec split, search. All names are real (2026-12).
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const PT = require("../../site/lib.js");

const LABELS = JSON.parse(fs.readFileSync(path.join(__dirname, "../fixtures/bundle_labels.json"), "utf8"));

test("bundleLabel agrees with scraper/match.py", () => {
  for (const c of LABELS) assert.equal(PT.bundleLabel(c.name), c.label, c.name);
});

test("splitName: brand and model as title, the rest as spec", () => {
  const cases = [
    ["｛AMD R5 9600X｝代理盒裝【6核/12緒】3.9G(↑5.4G)65W /帶內顯~任搭價~",
      "AMD R5 9600X", "代理盒裝 6核/12緒 3.9G(↑5.4G)65W/帶內顯", "任搭價"],
    ["限搭機｛技嘉 RTX5070Ti WINDFORCE OC SFF 16G｝2497MHz/31cm/三風扇/註四年",
      "技嘉 RTX5070Ti WINDFORCE OC SFF 16G", "2497MHz/31cm/三風扇/註四年", "限搭機"],
    ["MSI 微星｛M470PRO 1TB｝/Gen4/讀6000/寫4500/QLC顆粒【五年保】",
      "MSI 微星 M470PRO 1TB", "Gen4/讀6000/寫4500/QLC顆粒 五年保", null],
    // a part number in the brackets is not the name
    ["威剛 32G(雙通16G*2)D5-6000/CL36 LancerBlade矮 白｛AX5U6000C3616G-DCLAWH｝",
      "威剛 32G(雙通16G*2)D5-6000", "CL36 LancerBlade矮 白/AX5U6000C3616G-DCLAWH", null],
    ["Seagate 16TB【新梭魚】(512M/7200轉/2年保)｛ST16000DM001｝【限搭機】",
      "Seagate 16TB 新梭魚", "(512M/7200轉/2年保)/ST16000DM001", "限搭機"],
    ["華碩 TUF i5-14450HX/RTX5050/16G/512G/16吋 極曜黑｛FX610JH-0031D14450HX｝",
      "華碩 TUF i5-14450HX", "RTX5050/16G/512G/16吋 極曜黑/FX610JH-0031D14450HX", null],
    // unclosed bracket, no bracket at all
    ["｛WD 黑標 SN8100 2TB/Gen5 PCIe 5.0/讀14900/寫14000/TLC【五年保】",
      "WD 黑標 SN8100 2TB", "Gen5 PCIe 5.0/讀14900/寫14000/TLC 五年保", null],
    ["ASUS Ascent QSFP 連接線", "ASUS Ascent QSFP 連接線", "", null],
    // the discount notice stays readable, it is not a bundle price
    ["｛技嘉 RTX5060 OC Low Profile 8G｝2512MHz/19cm/三風扇/註冊四年 *任搭優惠中",
      "技嘉 RTX5060 OC Low Profile 8G", "2512MHz/19cm/三風扇/註冊四年 *任搭優惠中", null],
  ];
  for (const [name, title, spec, bundle] of cases) assert.deepEqual(PT.splitName(name), { title, spec, bundle }, name);
});

test("splitName never loses text except the bundle words, and always has a title", () => {
  const keep = (s) => Array.from(s.normalize("NFKC").replace(/[^A-Za-z0-9\u3400-\u9fff]/g, "")).sort().join("");
  for (const name of LABELS.filter((c) => !c.label && c.name).map((c) => c.name)) {
    const n = PT.splitName(name);
    assert.ok(n.title, name);
    assert.equal(keep(n.title + n.spec), keep(name), name);
  }
  assert.deepEqual(PT.splitName(""), { title: "", spec: "", bundle: null });
  assert.equal(PT.splitName("【】").title, "【】");
});

// ---- search ----------------------------------------------------------------------

const GPU = "顯示卡VGA", SSD = "固態硬碟 M.2｜SSD", CPU = "處理器 CPU", RAM = "記憶體 RAM";
const ITEMS = [
  { id: "ti", name: "限搭機｛技嘉 RTX5070Ti WINDFORCE OC SFF 16G｝2497MHz/31cm", group: "NVIDIA RTX5070Ti-16GB(GDDR7)", category: GPU },
  { id: "doom", name: "｛微星 RTX5070 12G DOCTOR DOOM EDITION OC｝【末日博士特仕版】", group: "NVIDIA RTX5070-12GB(GDDR7)", category: GPU },
  { id: "white", name: "｛ZOTAC RTX5070 AMP White Edition｝2587MHz/31cm", group: "NVIDIA RTX5070-12GB(GDDR7)", category: GPU },
  { id: "nv3", name: "｛金士頓 NV3 2TB｝/Gen4 PCIe 4.0/讀6000/寫5000【五年保】", group: "M.2 PCIe 4.0 (Gen4) SSD固態硬碟", category: SSD },
  { id: "hdd", name: "Seagate 2TB【新梭魚】(256M/7200轉/3年保)｛ST2000DM008｝", group: "3.5吋 Seagate", category: "2.5/3.5 傳統內接硬碟HDD" },
  { id: "9600x", name: "｛AMD R5 9600X｝代理盒裝【6核/12緒】3.9G(↑5.4G)65W /帶內顯", group: "AMD AM5 9000系列", category: CPU },
  { id: "ram", name: "威剛 32G(雙通16G*2)D5-6000/CL36 LancerBlade矮 白｛AX5U6000C3616G-DCLAWH｝", group: "桌上型記憶體 DDR5 雙通道", category: RAM },
  { id: "psu", name: "｛華碩 ROG THOR III 1000W｝雙8/白金/全模組", group: "華碩 ASUS【0800到府收送】", category: "電源供應器" },
  { id: "mb", name: "｛技嘉 B650M GAMING WIFI｝M-ATX/2.5G+無線", group: "AMD B650 / AM5", category: "主機板 MB" },
];
const find = (q) => PT.search(ITEMS, q).map((i) => i.id);

test("search: every query that used to find nothing", () => {
  assert.deepEqual(find("Kingston"), ["nv3"]);
  assert.deepEqual(find("希捷"), ["hdd"]);
  assert.deepEqual(find("NVMe 2TB"), ["nv3"]);
  assert.deepEqual(find("2TB SSD"), ["nv3"]);
  assert.deepEqual(find("顯示卡 5070"), ["ti", "doom", "white"]);
  assert.deepEqual(find("顯卡 5070"), ["ti", "doom", "white"]);
  assert.deepEqual(find("電源 1000W"), ["psu"]);
  assert.deepEqual(find("ryzen 9600x"), ["9600x"]);
  assert.deepEqual(find("Ryzen 5 9600X"), ["9600x"]);
});

test("search: a suffix is not found inside another word", () => {
  for (const q of ["5070 Ti", "5070ti", "RTX 5070 Ti", "rtx5070ti"]) assert.deepEqual(find(q), ["ti"], q);
  assert.deepEqual(find("5070"), ["ti", "doom", "white"]);
});

test("search: half-typed words and numbers already find something", () => {
  assert.deepEqual(find("507"), ["ti", "doom", "white"]);
  assert.deepEqual(find("9600"), ["9600x"]);
  assert.deepEqual(find("windf"), ["ti"]);
});

test("search: spelling of capacities, kits, width and case does not matter", () => {
  // coolpc writes "D5-6000" in the name and "DDR5" only in the group
  for (const q of ["ddr5 32g", "ＤＤＲ５ 32GB", "DDR5-6000 32 GB", "d5-6000", "6000 ddr5"]) assert.deepEqual(find(q), ["ram"], q);
  for (const q of ["16GB*2", "16gx2", "16g x2", "16G×2"]) assert.deepEqual(find(q), ["ram"], q);
  assert.deepEqual(find("2 tb"), ["nv3", "hdd"]);
  assert.deepEqual(find("b650"), ["mb"]);
  assert.deepEqual(find("華碩"), ["psu"]);
  assert.deepEqual(find("asus"), ["psu"]);
});

test("search: all terms are needed; an empty query matches everything", () => {
  assert.deepEqual(find("9600x 主機板"), []);
  assert.equal(find("  ").length, ITEMS.length);
  assert.equal(find("***").length, ITEMS.length);
});
