"""Spec parsers (scraper/specs.py).

Names marked "fixture" are copied verbatim from tests/fixtures/coolpc_trimmed.html.
GPU and HDD are not in the trimmed fixture; those names are hand-written in
coolpc's naming style and marked "hand-written".
"""

from pathlib import Path

import pytest

from scraper import specs, update
from scraper.sources import coolpc

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "coolpc_trimmed.html"


@pytest.fixture(scope="module")
def items() -> list[dict]:
    upd = update.build_update(update.State(), coolpc.parse_bytes(FIXTURE.read_bytes()),
                              "2026-12-11T10:17:00+08:00")
    return upd.latest["items"]


# -- bundle-only prices ---------------------------------------------------------

@pytest.mark.parametrize("name, bundle", [
    # fixture
    ("｛AMD R5 5600X MPK｝(含風扇)【6核/12緒】3.7G(↑4.6G)代理商三年保~搭機價~", True),
    ("｛AMD R5 8400F盒｝【6核/12緒】4.2G(↑4.7G)65W【任搭主機板】", True),
    ("威剛 單條16GB DDR5-4000/CL32｛AD5U400016G-S｝~組裝價~", True),
    ("美光 Micron Crucial｛BX500 1TB｝/2.5吋/讀540/寫500/TLC【三年保】限組裝~", True),
    ("三星 Samsung｛9100 PRO 1TB｝含散熱片/PCIe 5.0 x4/讀14700/寫13300/TLC【五年保】~限整機~", True),
    ("｛致態 ZhiTai TiPlus 9100 1TB｝/Gen5/PCIe 5.0/讀12000/寫10700/TLC【五年保】~送飲料提袋~", False),
    ("｛AMD R5 9600X｝代理盒裝【6核/12緒】3.9G(↑5.4G)65W /具RDNA內顯", False),
])
def test_bundle_price(name, bundle):
    assert specs.is_bundle_price(name) is bundle


# -- DRAM -------------------------------------------------------------------------

@pytest.mark.parametrize("name, cap", [
    # fixture
    ("｛UMAX 單條32GB DDR5-4800｝/CL40", (32, 32, 1)),
    ("威剛 單條16GB DDR5-5600/CL46｛AD5U560016G-S｝", (16, 16, 1)),
    ("十銓｛T-CREATE EXPERT 引領者 24G DDR5-6000｝/CL28 黑", (24, 24, 1)),
    ("｛UMAX 16GB(雙通8GB*2) DDR5 5600｝/CL46 含散熱片", (16, 8, 2)),
    ("威剛 32G(雙通16G*2)D5-5600/CL46 LancerBlade矮 黑｛AX5U5600C4616G-DTLABBK｝", (32, 16, 2)),
    ("｛Biwin 佰維 Black Opal DW100 RGB 48GB(雙通24GBx2) DDR5-6000｝CL28 黑", (48, 24, 2)),
    ("｛KLEVV(科賦)32GB(雙通道16GB*2)DDR5 6000/CL30 CRAS V RGB｝晶燦黑", (32, 16, 2)),
    ("海盜船 VENGEANCE 32G(16G*2)DDR5-6000/CL36 灰｛CMK32GX5M2E6000Z36｝", (32, 16, 2)),
    ("海盜船 VENGEANCE 128G(64G*2)DDR5-6000/CL40 黑｛CMK128GX5M2D6000C40｝", (128, 64, 2)),
    ("芝奇Flare X5 烈焰槍32GB(雙通16G*2)D5-6000 CL28黑｛F5-6000J2836G16GX2-FX5｝", (32, 16, 2)),
    ("｛Micron Crucial NB 雙通16G*2 DDR5 5600｝/CL46".replace("｛", "美光｛"), (32, 16, 2)),
    ("｛UMAX 16GB DDR4-3200｝(1024*8)超頻CL16", (16, 16, 1)),
    ("金士頓 32GB DDR4-3200 FURY Beast(獸獵者)｛KF432C16BB/32｝(2048*8)", (32, 32, 1)),
    ("芝奇G5 64G(64G*1) D5-5600 C46 ECC REG(F5-5600R4645A64GX1-G5)【客訂】", (64, 64, 1)),
    ("芝奇G5 128G(32G*4) D5-5600 C28 ECC REG(F5-5600R2834F32GQ4-G5)XMP【客訂】", (128, 32, 4)),
    ("金士頓32GB 5600MT/s D5 ECC CL46 DIMM 2Rx8 Hynix A｛KSM56E46BD8KM/32HA｝", (32, 32, 1)),
    ("｛UMAX 16GB(雙通道8G*2)DDR3-1600｝含散熱片(512*8)", (16, 8, 2)),
])
def test_dram_capacity(name, cap):
    assert specs.dram_capacity(name) == cap


@pytest.mark.parametrize("name, group, gen", [
    # fixture
    ("威剛 32G(雙通16G*2)D5-6000/CL36 LancerBlade矮 黑｛AX5U6000C3616G-DTLABBK｝", "桌上型記憶體 DDR5 雙通道", 5),
    ("威剛 32G(雙通16G*2)D5-6000/CL36 LancerBlade矮 黑｛AX5U6000C3616G-DTLABBK｝", "", 5),
    ("芝奇 G.SKILL 幻光戟 32GB(雙通16GB*2) D4-3200 CL16 黑銀｛F4-3200C16D-32GTZR｝", "", 4),
    ("｛UMAX NB 8GB DDR3L-1600｝低電壓(512*8)", "", 3),
    ("金士頓32GB 5600MT/s D5 ECC CL46 DIMM 2Rx8 Hynix A｛KSM56E46BD8KM/32HA｝", "", 5),
    ("｛UMAX 16GB DDR4-3200｝(1024*8)超頻CL16", "桌上型記憶體 DDR4", 4),
    ("no spec here", "", None),
])
def test_ddr_generation(name, group, gen):
    assert specs.ddr_generation(name, group) == gen


@pytest.mark.parametrize("group, name, form", [
    ("桌上型記憶體 DDR5 雙通道", "", "desktop"),
    ("筆記型記憶體 DDR5", "", "laptop"),
    ("伺服器專用記憶體 DDR5 RDIMM", "", "server"),
    ("", "｛UMAX NB 16GB DDR5 4800｝/CL40", "laptop"),
    ("", "金士頓16G 5600MT/s D5 ECC Reg CL46 DIMM 1R*8 Hynix A Rambus｛KSM56R46BS8/16HA｝", "server"),
    ("", "｛金士頓 單條16GB DDR5-5600｝/CL46", "desktop"),
])
def test_dram_form(group, name, form):
    assert specs.dram_form(group, name) == form


def test_every_fixture_dram_parses(items):
    ram = [it for it in items if it["category"].startswith("記憶體")]
    assert len(ram) > 150
    for it in ram:
        assert specs.ddr_generation(it["name"], it["group"]) in (3, 4, 5), it["name"]
        total, per, n = specs.dram_capacity(it["name"])
        assert per * n == total and total in (8, 16, 24, 32, 48, 64, 96, 128), it["name"]


# -- SSD / HDD --------------------------------------------------------------------

@pytest.mark.parametrize("name, gb, cls", [
    # fixture
    ("｛UMAX S330 240GB｝/2.5吋/讀520/寫450/3D NAND Flash【三年保】", 240, None),
    ("｛金士頓 A400 960G｝/2.5吋/讀500/寫450/TLC顆粒【三年保】", 960, "1TB"),
    ("｛金士頓 SKC600 1024G｝/2.5吋/讀550/寫520/SMI/3D TLC【五年保】", 1024, "1TB"),
    ("｛金士頓 SKC600 2048G｝/2.5吋/讀550/寫520/SMI/3D TLC【五年保】", 2048, "2TB"),
    ("威剛｛XPG S70 BLADE 1T｝/Gen4/讀7400/寫5500/ DRAM快取/贈散熱片【五年保】", 1000, "1TB"),
    ("威剛｛XPG MARS 980Blade 2TB｝/Gen5/讀14000/寫13000/SM2508台積電6nm製程-五年", 2000, "2TB"),
    ("｛金士頓 FURY Renegade G5 1TB｝/讀14200/寫11000/TLC/DRAM快取【五年保】", 1000, "1TB"),
    ("｛WD 黑標 SN8100 2TB/Gen5 PCIe 5.0/讀14900/寫14000/TLC【五年保】", 2000, "2TB"),
    ("十銓 T-Force GC PRO(石墨烯)4TB/Gen5 讀12500M/寫11000/DRAM快取【五年保】", 4000, None),
    ("｛致態 ZhiTai Ti600s 4096G｝/Gen4/PCIe 4.0/讀7400/寫6900/QLC~送疾風暴力吹塵器", 4096, None),
    ("三星 Samsung｛870 QVO 8TB｝/2.5吋/讀:560/寫:530/QLC【三年保】", 8000, None),
    # hand-written (HDD)
    ("WD 藍標 4TB 3.5吋 5400轉 256MB快取【二年保】", 4000, None),
    ("希捷 Seagate 那嘶狼 IronWolf 12TB 3.5吋 7200轉 256M【三年保】", 12000, None),
])
def test_storage_capacity(name, gb, cls):
    assert specs.storage_capacity_gb(name) == gb
    assert specs.capacity_class(gb) == cls


@pytest.mark.parametrize("group, iface", [
    ("2.5吋 SATA3 SSD固態硬碟", "sata"),
    ("M.2 PCIe 5.0 (Gen5) SSD固態硬碟", "nvme"),
    ("M.2 PCIe 4.0 (Gen4) SSD固態硬碟", "nvme"),
    ("M.2 PCIe 3.0 (Gen3) SSD固態硬碟", "nvme"),
    ("M.2 2230 PCIe 4.0 (Gen4) SSD固態硬碟", None),  # form-factor premium, left out
    ("M.2 2242 PCIe 4.0 (Gen4) SSD固態硬碟", None),
])
def test_ssd_interface(group, iface):
    assert specs.ssd_interface(group) == iface


def test_every_fixture_ssd_parses(items):
    ssd = [it for it in items if it["category"].startswith("固態")]
    assert len(ssd) > 100
    for it in ssd:
        gb = specs.storage_capacity_gb(it["name"])
        assert gb and 200 <= gb <= 8200, it["name"]


# -- GPU (hand-written) -----------------------------------------------------------

@pytest.mark.parametrize("name, family", [
    ("華碩 DUAL-RTX4060TI-O8G-EVO(2565MHz/22.7cm/三年保)", "RTX 4060 Ti 8G"),
    ("華碩 PRIME-RTX5060TI-O16G(2602MHz/30.4cm/三年保)", "RTX 5060 Ti 16G"),
    ("技嘉 RTX5070Ti WINDFORCE OC SFF 16G(2512MHz/30.4cm/四年保)", "RTX 5070 Ti 16G"),
    ("微星 RTX 5070 Ti 16G VENTUS 3X OC(2482MHz/30.3cm/三年保)", "RTX 5070 Ti 16G"),
    ("微星 RTX 5080 16G GAMING TRIO OC(2730MHz/33.8cm/三年保)", "RTX 5080 16G"),
    ("華碩 TUF-RTX5090-O32G-GAMING(2565MHz/34.8cm/四年保)", "RTX 5090 32G"),
    ("技嘉 RTX4070 SUPER WINDFORCE OC 12G(2520MHz/26.1cm/四年保)", "RTX 4070 SUPER 12G"),
    ("撼訊 RX9070XT Red Devil 16G(2520MHz/33.4cm/三年保)", "RX 9070 XT 16G"),
    ("華擎 RX 9060 XT Challenger 8GB OC(3320MHz/22.9cm/三年保)", "RX 9060 XT 8G"),
    ("藍寶石 PULSE RX 7900 XTX 24G GDDR6(2525MHz/31.3cm/二年保)", "RX 7900 XTX 24G"),
    ("華擎 Intel Arc B580 Challenger 12GB OC(2740MHz/27cm/三年保)", "Arc B580 12G"),
    ("微星 GeForce RTX 3050 VENTUS 2X 6G OC(1492MHz/18.9cm/三年保)", "RTX 3050 6G"),
    ("技嘉 GTX1650 D6 OC 4G(1635MHz/19.1cm/三年保)", "GTX 1650 4G"),
])
def test_gpu_family(name, family):
    assert specs.gpu_family(name) == family


def test_gpu_falls_back_to_group_and_single_vram_table():
    # hand-written: chip from the group, VRAM from the single-size table
    assert specs.gpu_family("華碩 ROG ASTRAL OC 白(2730MHz/35.8cm/四年保)", "NVIDIA RTX5090 32G 系列") == "RTX 5090 32G"
    assert specs.gpu_family("微星 RTX 5070 VENTUS 2X OC(2542MHz/24.2cm/三年保)") == "RTX 5070 12G"
    assert specs.gpu_family("NVIDIA RTX PRO 6000 Blackwell 96G 工作站卡") is None
    assert specs.gpu_family("顯示卡支撐架") is None


@pytest.mark.parametrize("name, group, family", [
    # live page 2026-12-16: same chip with and without VRAM in the name -> one series
    ("｛ZOTAC RTX5060 SOLO｝2497MHz/17cm/單風扇/註冊五年", "NVIDIA RTX5060-8GB(GDDR7)", "RTX 5060 8G"),
    ("｛技嘉 RTX5060 WINDFORCE OC 8G｝2512MHz/20cm/雙風扇/註冊四年", "NVIDIA RTX5060-8GB(GDDR7)", "RTX 5060 8G"),
    ("｛ZOTAC RTX5070 Twin Edge OC｝2542MHz/24cm/雙風扇/註五年", "NVIDIA RTX5070-12GB(GDDR7)", "RTX 5070 12G"),
    ("｛ZOTAC RTX5050 SOLO｝2572MHz/17cm/單風扇/註冊五年", "NVIDIA RTX5050-8GB(GDDR6)", "RTX 5050 8G"),
    ("｛藍寶石 氮動 NITRO+ RX9070XT OC Crimson Desert｝赤血沙漠版/註五年", "AMD Radeon RX9070XT-16G", "RX 9070 XT 16G"),
    ("｛技嘉 RX9070 GAMING OC 16G｝2700MHz/29cm/三風扇/五年保", "AMD Radeon RX9070-16G", "RX 9070 16G"),
    ("｛某牌 RX9070 GAMING OC｝2700MHz/29cm/三風扇", "AMD Radeon RX9070-16G", "RX 9070 16G"),
    # several VRAM sizes and none in the name: not guessed
    ("｛ZOTAC RTX3050 ECO SOLO｝1777MHz/15cm/單風扇/註冊四年保", "NVIDIA RTX3050-8GB", None),
    ("｛ZOTAC RTX3060 Twin Edge｝1777MHz/23cm/雙風扇/註四年", "NVIDIA RTX3060-12GB", None),
    ("｛技嘉 AORUS RTX5060Ti AI BOX｝2572MHz/外接式顯示卡", "NVIDIA RTX5060Ti-16GB(GDDR7)", None),
    ("｛某牌 RX9060XT GAMING OC｝3320MHz", "AMD Radeon RX9060XT-16G", None),
])
def test_gpu_without_vram_in_name(name, group, family):
    assert specs.gpu_family(name, group) == family


@pytest.mark.parametrize("name, family", [
    # chip written without spaces / hyphens, VRAM glued to the suffix
    ("RX9060XT GAMING OC 16G", "RX 9060 XT 16G"),
    ("RX9060XT16G", "RX 9060 XT 16G"),
    ("RX9070GRE 12G-L/OC Hellhound", "RX 9070 GRE 12G"),
    ("RX9070GRE12G", "RX 9070 GRE 12G"),
    ("RX9070GRE", "RX 9070 GRE 12G"),
    ("RTX5060TI16G", "RTX 5060 Ti 16G"),
    ("RTX5060Ti-8G", "RTX 5060 Ti 8G"),
    ("RTX5070TI", "RTX 5070 Ti 16G"),
    ("RX9070 GAMING OC 16G", "RX 9070 16G"),
])
def test_gpu_names_without_spaces(name, family):
    assert specs.gpu_family(name) == family


def test_single_vram_table_has_no_multi_vram_chips():
    for chip in ("RTX 3050", "RTX 3060", "RTX 4060 Ti", "RTX 5060 Ti", "RX 9060 XT", "Arc A770"):
        assert chip not in specs.SINGLE_VRAM_GB


# -- CPU --------------------------------------------------------------------------

@pytest.mark.parametrize("name, model", [
    # fixture
    ("｛Intel Core Ultra 5 225F｝【10核】3.3G(↑4.9G) /20M /無內顯【代理盒裝】", "Core Ultra 5 225F"),
    ("｛Intel Core Ultra 5 250K Plus｝【18核】4.2G(↑5.3G) /30M /內顯Xe-core /無風扇【代理盒裝】", "Core Ultra 5 250K Plus"),
    ("｛Intel i5-14400｝【10核/16緒】2.5GHz(↑4.7G) /20M /UHD730 /65W 【代理盒裝】", "i5-14400"),
    ("｛Intel Xeon W5-2455X｝【12核/24緒】3.20GHz(↑4.6GHz) /30M /200W 【代理盒裝】", "Xeon W5-2455X"),
    ("｛AMD R5 5600X MPK｝(含風扇)【6核/12緒】3.7G(↑4.6G)代理商三年保", "Ryzen 5 5600X"),
    ("｛AMD R7 7800X3D Tray盤｝【8核/16緒】4.2G(↑5.0G)96M/120W/具內顯三年保", "Ryzen 7 7800X3D"),
    ("｛AMD R5 8400F盒｝【6核/12緒】4.2G(↑4.7G)65W", "Ryzen 5 8400F"),
    ("｛AMD R5 9600X｝代理盒裝【6核/12緒】3.9G(↑5.4G)65W /具RDNA內顯", "Ryzen 5 9600X"),
    ("｛AMD R9 9950X3D2｝雙3D-V-Cache技術【16核/32緒】4.3G(↑5.6G)200W /具內顯", "Ryzen 9 9950X3D2"),
    ("｛AMD Ryzen TR 9960X盒｝【24核/48緒】4.2G(↑5.4G)350W /128M /4nm", "Threadripper 9960X"),
    ("｛AMD Ryzen TR PRO 9995WX盒｝【96核/192緒】2.5G(↑5.4G)350W /384M /4nm", "Threadripper PRO 9995WX"),
    # hand-written
    ("｛AMD Ryzen 7 9800X3D｝散裝【8核/16緒】", "Ryzen 7 9800X3D"),
    ("｛Intel i7-14700KF｝【20核/28緒】散裝", "i7-14700KF"),
])
def test_cpu_model(name, model):
    assert specs.cpu_model(name) == model


def test_every_fixture_cpu_parses_and_box_tray_merge(items):
    cpus = [it for it in items if it["category"].startswith("處理器")]
    models = [specs.cpu_model(it["name"]) for it in cpus]
    assert None not in models
    # 5600X (MPK and its 搭機價 listing) and 8400F (盒 and 任搭) are one model each
    assert models.count("Ryzen 5 5600X") == 2
    assert models.count("Ryzen 5 8400F") == 2
