"""Synthetic product catalogue (about 130 items, like the PS "demo catalogue shows 132 contract items").

Part 1 = the official items from the problem statement (exact names, list prices, stock).
Part 2 = generated filler items so the catalogue looks real. They are produced by simple loops, with no randomness,
         so every run gives the same data. Their prices are deliberately HIGHER than the official picks of the same
         type (e.g. every laptop costs more than VL-14 at 50 units), so the buying-assistant scenarios in the problem
         statement (cheapest suitable item, "above limit" at 50,500, no headset under 3,000) stay true.

Row format: (sku, name, category, specifications, list_price, stock, lead_time_days, supplier_index)
supplier_index: 0 = ProcureHub Trade, 1 = Nexa Office Supplies, 2 = Orbit IT Distribution
"""

OFFICIAL = [
    ("VL-14", "Vertex Business Laptop 14", "Laptops",
     {"ram": "16 GB", "storage": "512 GB SSD", "display": "14 inch", "warranty": "3-year on-site"}, 62000, 120, 3, 0),
    ("CV-24", "ClearView 24 Monitor", "Monitors",
     {"size": "24 inch", "panel": "IPS", "resolution": "Full HD"}, 10900, 85, 4, 0),
    ("DK-C1", "DockPro USB-C Dock", "Docks & Accessories",
     {"displays": "dual display", "charging": "100 W", "connection": "USB-C"}, 8900, 40, 5, 0),
    ("EL-T2", "ErgoLite Task Chair", "Furniture",
     {"back": "mesh", "warranty": "5-year", "type": "task chair"}, 7400, 12, 10, 0),      # only 12 in stock (low)
    ("PP-A4", "PaperPlus A4 75 gsm, box of 5 reams", "Stationery",
     {"size": "A4", "weight": "75 gsm", "pack": "box of 5 reams"}, 1190, 860, 3, 0),
    ("HS-H200", "ClearTalk H200 Headset", "Audio & Video",
     {"type": "over-ear", "microphone": "noise cancelling", "connection": "USB"}, 3900, 60, 5, 0),
]

# Prices the problem statement fixes for Meridian: sku -> {min_qty: unit_price}
OFFICIAL_MERIDIAN_PRICES = {
    "VL-14": {1: 54900, 10: 52700, 50: 50500},
    "CV-24": {1: 9400, 10: 8900, 50: 8500},
    "DK-C1": {1: 7900, 10: 7500, 50: 7200},
    "EL-T2": {1: 6600, 10: 6200, 50: 5900},
    "PP-A4": {1: 1120, 50: 1050},
    "HS-H200": {1: 3450},
}
OFFICIAL_ZENITH_PRICES = {"VL-14": {1: 55900, 10: 53900, 50: 51900}}


def _generated() -> list[tuple]:
    rows = []

    def add(prefix, n, name, cat, specs, price, supplier):
        # stock and lead time come from the running number, so they look varied but never change between runs
        stock = 8 if n % 13 == 0 else 25 + (n * 37) % 260
        rows.append((f"{prefix}-{n:02d}", name, cat, specs, price, stock, 3 + n % 9, supplier))

    n = 0
    for brand in ("Nimbus", "Lite", "Arcadia"):                       # laptops: all dearer than VL-14
        for ram, ssd, size, base in ((16, 512, "14", 63900), (16, 512, "15.6", 66500), (32, 1024, "16", 91500),
                                     (16, 1024, "13.3", 72500)):
            n += 1
            add("LP", n, f"{brand} {size} Laptop {ram}GB", "Laptops",
                {"ram": f"{ram} GB", "storage": f"{ssd} GB SSD", "display": f"{size} inch", "warranty": "3-year"},
                base + n * 150, 2)
    n = 0
    for brand in ("ViewMax", "Pixora"):                               # monitors: all dearer than CV-24
        for size, panel, base in ((24, "VA", 12400), (24, "IPS", 13900), (27, "IPS", 17400), (27, "QHD", 21500),
                                  (32, "4K", 33500)):
            n += 1
            add("MN", n, f"{brand} {size} Monitor {panel}", "Monitors",
                {"size": f"{size} inch", "panel": panel, "resolution": "4K" if panel == "4K" else "Full HD"},
                base + n * 90, 2)
    n = 0
    for name, base in (("Mini Dock", 9400), ("Thunderbolt Dock", 17900), ("Dual HDMI Dock", 10400),
                       ("Laptop Stand", 2300), ("Wireless Keyboard and Mouse", 2400), ("Ergonomic Mouse", 1900),
                       ("USB-C Hub 7-in-1", 3100), ("Webcam Cover Pack", 400), ("Laptop Sleeve 14 inch", 1100),
                       ("Power Strip 6-socket", 1300), ("HDMI Cable 2 m", 450), ("USB-C Cable 1 m", 650)):
        n += 1
        add("AC", n, name, "Docks & Accessories", {"warranty": "1-year"}, base, 1)
    n = 0
    for name, base, spec in (("Mesh Ergonomic Chair", 12900, "mesh"), ("Executive Chair", 18500, "leather"),
                             ("Visitor Chair", 7900, "fabric"), ("Conference Chair", 8900, "fabric"),
                             ("Office Desk 140 cm", 11500, "laminate"), ("Office Desk 160 cm", 13900, "laminate"),
                             ("Standing Desk", 27500, "adjustable"), ("Steel Cabinet 2-door", 14500, "steel"),
                             ("Filing Cabinet 4-drawer", 16800, "steel"), ("Bookshelf 5-tier", 7900, "wood"),
                             ("Meeting Table 8-seat", 32500, "laminate"), ("Whiteboard 4x3 ft", 3600, "magnetic"),
                             ("Pedestal Drawer Unit", 6400, "steel"), ("Reception Sofa 3-seat", 24500, "fabric")):
        n += 1
        add("FN", n, name, "Furniture", {"material": spec}, base, 1)
    n = 0
    for name, base in (("A3 Print Ream 80 gsm", 760), ("Ball Pens Blue, box of 10", 120), ("Gel Pens Black, box of 10", 180),
                       ("Lever Arch Files, pack of 20", 1450), ("Sticky Notes 3x3, pack of 12", 310),
                       ("Heavy Duty Stapler", 640), ("Staple Pins, box of 10", 90), ("Highlighters, pack of 6", 210),
                       ("Whiteboard Markers, pack of 4", 240), ("Spiral Notebook A5, pack of 5", 290),
                       ("Document Folders, pack of 50", 520), ("Metal Clips, box of 100", 60),
                       ("Desk Organiser", 540), ("Correction Tape, pack of 5", 180), ("Permanent Markers, pack of 12", 420),
                       ("Envelopes DL, pack of 100", 380), ("Binder Clips, box of 12", 110), ("Wall Calendar 2027", 250),
                       ("Business Card Holder", 190), ("Label Stickers, pack of 10 sheets", 160),
                       ("Scissors Office 8 inch", 140), ("Tape Dispenser with 3 rolls", 230),
                       ("Hole Punch 2-hole", 360), ("Clipboard A4, pack of 5", 330)):
        n += 1
        add("ST", n, name, "Stationery", {"pack": "standard"}, base, 1)
    n = 0
    for name, base in (("ClearTalk H100 Basic Headset", 4800), ("ClearTalk H300 Wireless Headset", 6900),
                       ("ClearTalk H500 Pro Headset", 9400), ("VoiceMax Speakerphone", 6400),
                       ("SeeClear 1080p Webcam", 4100), ("SeeClear 4K Webcam", 8200), ("Desk Microphone USB", 3800),
                       ("Conference Camera", 21500), ("Portable Speaker", 2900), ("Meeting Room Display 55 inch", 54000)):
        n += 1
        add("AV", n, name, "Audio & Video", {"warranty": "1-year"}, base, 2)
    n = 0
    for name, base in (("Wi-Fi 6 Router", 7400), ("24-port Network Switch", 12900), ("48-port Network Switch", 24500),
                       ("Cat6 Cable 20 m", 650), ("Cat6 Patch Panel 24-port", 3200), ("Wireless Access Point", 9800),
                       ("Network Rack 9U", 14800), ("UPS 1 kVA", 8900), ("External SSD 1 TB", 8400),
                       ("USB Flash Drive 64 GB", 650)):
        n += 1
        add("NW", n, name, "Networking & Storage", {"warranty": "2-year"}, base, 2)
    n = 0
    for name, base in (("Laser Printer Mono", 14500), ("Colour Laser Printer", 28900), ("Multifunction Printer", 22400),
                       ("Toner Cartridge Black", 4200), ("Toner Cartridge Colour Set", 11800), ("Label Printer", 6900),
                       ("Document Scanner", 17600), ("Shredder 12-sheet", 9500), ("Guillotine Trimmer", 1400),
                       ("Laminator A4", 2600)):
        n += 1
        add("PR", n, name, "Printers & Consumables", {"warranty": "1-year"}, base, 1)
    n = 0
    for name, base in (("Tea Bags, box of 100", 260), ("Instant Coffee 500 g", 640), ("Sugar Sachets, box of 200", 220),
                       ("Drinking Cups, pack of 100", 140), ("Water Dispenser", 11800), ("Electric Kettle 1.5 L", 1900),
                       ("Microwave Oven 20 L", 6900), ("Refrigerator 190 L", 17500), ("Hand Wash Liquid 5 L", 780),
                       ("Floor Cleaner 5 L", 620), ("Sanitiser Gel 500 ml", 230), ("Dustbin 20 L, pack of 3", 540),
                       ("Garbage Bags, pack of 90", 310), ("Tissue Boxes, pack of 10", 420), ("Mop Set", 880),
                       ("First Aid Kit", 1900), ("Fire Extinguisher 2 kg", 3400), ("Desk Fan", 2400),
                       ("LED Desk Lamp", 1300), ("Extension Board 4 m", 560), ("Wall Clock", 480),
                       ("Door Mat", 650), ("Visitor Badge Holders, pack of 50", 700), ("Signage Board A3", 900)):
        n += 1
        add("FC", n, name, "Pantry & Facilities", {"pack": "standard"}, base, 1)
    return rows


ITEMS = OFFICIAL + _generated()
