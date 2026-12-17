# micro-itx-nas-4

A compact, **10.7 L** 3D-printable desktop NAS enclosure combining a **Mini-ITX** motherboard, an off-the-shelf **4-bay 3.5" SAS/SATA trayless hot-swap cage** (SilverStone FS304-12G — no custom PCB required), a **fanless 250 W GaN ATX PSU** (HDPLEX), a **low-profile PCIe slot**, a **20×4 I2C status LCD**, illuminated power/reset switches, integrated **dust filtration on every side, top, and rear fan opening** (floor PSU vent intentionally unfiltered for passive convection), and an optional co-printed **Clear PETG light guide** for the motherboard's built-in addressable RGB LEDs.

Every printable part is provided in **3MF** format alongside native **AP214 STEP** solids/assemblies, a single **TOML parameter file**, **1:1 dust-filter cutting stencils**, and a **fully offline interactive 3D HTML viewer**.

> **AI Disclosure:** I developed this design with generative AI assistance (Gemini and Claude) through iterative test prints and physical assemblies against real hardware. At the end of the day, it is a working NAS sitting on my shelf now.

### Completed Build Photos (PC-CF + Clear PETG + TPU)

| Front-Right 3/4 | Front-Left 3/4 |
|---|---|
| ![Completed Build Front-Right](output/renders/00a_built_front_right.jpg) | ![Completed Build Front-Left](output/renders/00b_built_front_left.jpg) |

| Rear-Left 3/4 | Rear-Right 3/4 |
|---|---|
| ![Completed Build Rear-Left](output/renders/00c_built_rear.jpg) | ![Completed Build Rear-Right](output/renders/00d_built_rear_right.jpg) |

![Completed Build Internal Hardware Layout](output/renders/00e_built_internal.jpg)

*Note: The completed build photos above have studio-retouched backgrounds with external cables removed for visual clarity; rear port shapes, colors, and labels in these photos are not accurate. Refer to the CAD studio renders, STEP models, and interactive 3D viewer below for exact enclosure geometry (off-the-shelf hardware ports and heatsinks in the CAD assembly are illustrative reference models).*

### CAD Studio Renders

| Front 3/4 View | Rear 3/4 View |
|---|---|
| ![Front 3/4 Hero Render](output/renders/01_front_hero.png) | ![Rear 3/4 Hero Render](output/renders/02_rear_hero.png) |

| Internal Hardware Layout | Exploded Assembly |
|---|---|
| ![Internal Hardware Cutaway](output/renders/03_internal_cutaway.png) | ![Exploded Assembly Overview](output/renders/04_exploded_assembly.png) |

> **Interactive 3D Viewer:** **[Open the live interactive 3D assembly viewer](https://jujuba-software.github.io/micro-itx-nas-4/)** directly in your browser, or download [`output/viewer/index.html`](output/viewer/index.html) to run 100% offline with zero network calls *(powered by the [`hwkit`](https://codeberg.org/AlexanderSidorenko/hwkit) viewer runtime and Three.js r128)*. Orbit, zoom, right-click any part to hide it, toggle **Assembled / Service Open / Exploded** views, slice along **X / Y / Z** section planes, highlight touching **Mates**, or step through the **10-step assembly guide** in 3D.

---

## At-a-Glance Specifications

| Feature | Specification |
|---|---|
| **Outer Envelope** | `228.0 (W) × 199.0 (D) × 237.0 (H) mm` chassis body (`~212.8 mm` overall depth including front switches & rear GPU boss / fan overlay; `246.0 mm` tall on `9.0 mm` TPU feet) — **`10.7 L`** |
| **Minimum Printer Bed** | `230 × 205 × 135 mm` (fits Prusa MK4 / CORE One / XL, Bambu Lab P1 / X1, Voron 250+) |
| **Drive Bays** | **4× 3.5" SAS-12G / SATA trayless hot-swap** via SilverStone FS304-12G all-aluminum cage |
| **Motherboard** | Standard Mini-ITX (`170.18 × 170.18 mm`); verified with Gigabyte B550I AORUS PRO AX (rev. 1.3) on `8.0 mm` integrated standoffs |
| **CPU Cooler Clearance** | `≤ 78 mm` above IHS (`78.0 mm` with `0.4 mm` taped top dust mesh, `78.4 mm` to lid underside); verified with `37 mm` Noctua NH-L9a-AM4 (`~41 mm` intake plenum) |
| **PCIe Expansion** | 1× single-slot Low-Profile / half-height PCIe card (`19.7 mm` rear bracket window, `≤ 22 mm` max cooler thickness to left filter pocket, `≤ 140 mm` heatsink length; verified with passive GT 710 LP) |
| **Power Supply** | HDPLEX 250W GaN Passive AIO ATX PSU (flat mount, upward DC connectors) + rear panel-mount IEC 320 C14 inlet |
| **Front Controls & Display** | 20×4 character LCD (2004A + I2C backpack) via RP2040-Zero over internal USB 2.0, `12 mm` Reset/HDD-LED & `16 mm` Power/PWR-LED switches, `148 mm` front light guide for the motherboard's built-in addressable RGB LEDs |
| **Dust Filtration** | 8 serviceable filters covering all intakes + rear `80 mm` fan exhaust seam (1:1 US Letter stencil PDF included) |
| **Fasteners** | Direct-thread M3 (`Ø2.7 mm` pilot) & M5 (`Ø4.5 mm` pilot) — **no heat-set inserts required** |
| **Estimated Filament** | `~0.9–1.2 kg` PC-CF or PETG-CF (`1,130 cm³` solid), `~32 g` TPU 95A (`28 cm³`), `~20 g` Clear PETG (`15 cm³`) |

---

## Repository Structure

```text
micro-itx-nas-4/
├── flake.nix / flake.lock           # Optional Nix flake (devShell, nix run targets, nix flake check)
├── params.toml                      # 1. Single source of truth for all input dimensions & tolerances (mm)
├── cad/
│   ├── params.py                    # Loads params.toml and computes derived coordinates
│   ├── geometry.py                  # Analytical CadQuery B-Rep enclosure builders & full interference audit
│   ├── hardware.py                  # High-detail multi-color B-Rep reference models for off-the-shelf hardware
│   └── metadata.py                  # Deterministic metadata scrubbing for STEP and 3MF exports
├── scripts/
│   ├── run_cq.sh                    # Portable CadQuery runner (plain Python / venv setup)
│   ├── generate_3mf.py              # 2. Generates all 10 print-ready 3MF files (manifold-verified)
│   ├── generate_step.py             # 3. Generates individual STEP parts + enclosure & full assemblies
│   ├── generate_viewer.py           # 4. Generates offline interactive 3D HTML viewer (hwkit runtime)
│   ├── generate_stencils.py         # Generates 1:1 US Letter dust-filter cutting stencil PDF
│   ├── export_render_meshes.py      # Exports temporary meshes for Blender studio renders
│   └── render_views.py              # Blender Cycles studio render script + PNG metadata stripper
├── output/                          # 5. All generated deliverables (metadata-scrubbed)
│   ├── 3mf/                         # 10 print-ready 3MF files (single- & multi-material)
│   ├── step/                        # AP214 STEP assemblies + 11 individual B-Rep part STEP files
│   ├── renders/                     # 5 studio-retouched build photos (JPG) + 4 Cycles CAD renders (PNG)
│   ├── stencils/                    # 1:1 US Letter dust-filter mesh cutting stencils (PDF)
│   └── viewer/index.html            # Standalone offline interactive 3D viewer
├── third_party/                     # Upstream hwkit viewer runtime & Three.js r128 with verbatim licenses
├── LICENSE-HARDWARE                 # CC BY-SA 4.0 (3D models, STEP, 3MF, renders, docs)
├── LICENSE                          # MIT License (parametric scripts & tooling)
└── README.md                        # 6. Bill of Materials, printing guide, assembly manual, licenses
```

---

## Bill of Materials (BOM)

### Core Hardware & Electronics

| Component | Model / Specification | Qty | Link | Notes |
|---|---|---|---|---|
| **4-Bay 3.5" Hot-Swap Cage** | SilverStone FS304-12G (`SST-FS304B-12G`, 3×5.25" to 4×3.5" SAS-12G/SATA) | 1 | [Amazon](https://www.amazon.com/dp/B0BB5Z1GF6) | Installed right-side-up; rear `80 mm` fan housing sits flush with rear wall |
| **Mini-ITX Motherboard** | Gigabyte B550I AORUS PRO AX (rev. 1.3, AM4 Mini-ITX) | 1 | [Amazon](https://www.amazon.com/dp/B089FWWN62) · [Specs](https://www.gigabyte.com/us/Motherboard/B550I-AORUS-PRO-AX-rev-13) | Rear fascia skirt & Wi-Fi plug are tuned to this board's integrated I/O shield; any Mini-ITX board fits the `8 mm` standoffs (adjust `params.toml` `[rear_plate]` if using another I/O shield) |
| **Power Supply** | HDPLEX 250W GaN Passive AIO ATX PSU (`55 × 25 × 170 mm`) | 1 | [HDPLEX](https://hdplex.com/hdplex-fanless-250w-gan-aio-atx-psu.html) | Mounted flat with DC plugs facing up (`+Z`); **includes panel-mount IEC 320 C14 AC inlet and AC input cable** |
| **CPU Cooler** | Noctua NH-L9a-AM4 (`37 mm` low-profile) | 1 | [Amazon](https://www.amazon.com/dp/B075SG1T3X) | Up to `78 mm` tall coolers fit beneath the top lid (`78.0 mm` with `0.4 mm` taped dust mesh) |
| **Low-Profile PCIe Card** | Maxsun GeForce GT 710 2GB LP Fanless (or LP HBA / 10GbE NIC) | 1 | [Amazon](https://www.amazon.com/dp/B08R8NZB3Y) | Requires standard low-profile PCI-SIG bracket; tested with fanless GT 710 LP |
| **Slim SATA Data Cables** | Ultra-slim short SATA 3.0 cables | 4 | [Amazon](https://www.amazon.com/dp/B0CDQJ4V7V) | **Important:** slim profile and compact length are required to route cleanly above the FS304-12G fan housing — bulky standard SATA cables will not fit |
| **Dust Filter Mesh** | DIY Cut-to-Fit PVC PC Fan Mesh (`400 × 300 mm`, `~0.4 mm` thick) | 1 pack | [Amazon](https://www.amazon.com/dp/B0BHSS55RM) | Cut all 8 filters using `output/stencils/dust-filter-stencils-letter-1to1.pdf` |
| **20×4 Character LCD** | 2004A 20×4 LCD with pre-soldered PCF8574 I2C backpack (`98 × 60 mm` PCB) | 1 | [Amazon](https://www.amazon.com/dp/B07TXGD3WS) | Optional status display; **most 2004A PCF8574 backpacks run at `5 V` with `5 V` I²C pull-ups — use a bidirectional `3.3 V ↔ 5 V` I²C level shifter with RP2040-Zero** (or a `3.3 V`-compatible module) |
| **LCD Controller MCU** | Waveshare RP2040-Zero (`23.5 × 18.0 mm`) | 1 | [Amazon](https://www.amazon.com/dp/B09SBCKYSC) | Connects to motherboard internal USB 2.0 header via short USB-C cable; `3.3 V`-only GPIO (do not wire directly to `5 V` I²C pull-ups) |
| **Front Panel Switches** | `12 mm` (Reset + HDD LED) & `16 mm` (Power + Power LED) momentary illuminated metal pushbuttons with motherboard `F_PANEL` leads | 1 set | [Amazon](https://www.amazon.com/dp/B0FVRS9Q7F) | `Ø12 mm` (`≤ 18 mm` rear body depth) + `Ø16 mm` (`≤ 28 mm` rear body depth), momentary action, wired for motherboard `F_PANEL` LED headers |

### Fasteners (No Heat-Set Inserts Needed)

| Fastener | Qty | Where Used |
|---|---|---|
| **`M3 × 8 mm` DIN 912 / ISO 4762 SHCS** | **27** | All standard enclosure joints: feet (4), PSU clamp (2), IEC inlet (2), HDD cage retention (1), Mid-Plane front-left (1), motherboard standoffs (4), Upper Wall Frame tabs (4), Rear Compute Plate (4), GPU L-bracket (1), Top Lid (4) |
| **`M3 × 4 mm` SHCS + `0.5–1.0 mm` M3 washer** *(or 4× `M3 × 8 mm` + `5 mm` spacer under screw head)* | **4** | 20×4 Character LCD bosses (`1.5 mm` PCB + `2.4 mm` blind pilot depth; place the washer/spacer **under the screw head on the rear side of the PCB** so `1.5–2.0 mm` of thread engages the pilot with `0.4–0.9 mm` bottoming clearance) |
| **`M5 × 12–16 mm` DIN 912 / ISO 4762 SHCS** | **4** | Lower Base ↔ Mid-Plane structural corners (`≤ 5.0 mm` head height so the front-center head clears the light-guide underlay) |
| **Existing `M2.5` tapered Phillips fan screws** | **4** | Reused from the SilverStone FS304-12G rear `80 mm` fan to clamp `08_RearFanFilterOverlay` (`Ø4.4 mm` 90° head; verify adequate remaining thread engagement through the `1.3 mm` overlay) |

**Direct-Threading Guidelines:**
- Every structural screw self-taps directly into printed `Ø2.7 mm` (M3) or `Ø4.5 mm` (M5) pilots in PC-CF / PETG-CF — **no heat-set inserts are required**.
- Print with **4–5 perimeters** so every pilot hole has solid surrounding walls.
- Drive screws **by hand** (hex key, no power driver) and stop as soon as the joint seats snug to avoid stripping printed threads. The 4 Top Lid screws sit `0.10 mm` sub-flush in cylindrical counterbores, and the 4 TPU foot screws sit `2.0 mm` recessed inside `5.0 mm` foot counterbores with `0.0 mm` nominal internal floor protrusion (even under TPU compression, the floor sits `2.0 mm` clear below the drive cage and PSU; *note: the deepened `9.0 mm` foot is CAD-verified and has not yet been test-printed*).

---

## 3D Printing Guide

### Printable 3MF Files (`output/3mf/`)

All 10 `.3mf` files are pre-oriented flat on the build plate (`Z = 0`) and verified watertight manifold (`edge valence == 2`).

| 3MF File | Material | Qty | Build-Plate Orientation | Supports | Solid Vol. |
|---|---|---|---|---|---|
| `01_LowerBase.3mf` | PC-CF | 1 | Bottom face down | None | `540.6 cm³` |
| `02_MidPlane.3mf` | PC-CF | 1 | Bottom face down | None | `192.2 cm³` |
| `03_RearComputePlate.3mf` | PC-CF | 1 | Inner flat face down | Build-plate only (`snug` or `grid`) | `32.2 cm³` |
| `04_UpperWallFrame_MultiMaterial.3mf` | PC-CF + Clear PETG | 1 | Bottom face down | None | `220.2 + 14.8 cm³` |
| `05_TopLid.3mf` | PC-CF | 1 | Top face down | None | `133.1 cm³` |
| `06_PSUClamp.3mf` | PC-CF | 1 | Flat | None | `4.7 cm³` |
| `07a_Foot_TPU.3mf` | TPU 95A | **4** | Wide `Ø28 mm` face down, pocket up | None | `4.6 cm³` ea. |
| `07b_HDDRails_x2_TPU.3mf` | TPU 95A | 1 (pair) | Flat | None | `9.0 cm³` |
| `08_RearFanFilterOverlay.3mf` | PC-CF | 1 | Outer face down | None | `7.0 cm³` |
| `09_WiFiHolePlug_TPU.3mf` | TPU 95A | 1 | Flat cap face down | None | `0.7 cm³` |

### Material Selection & Slicer Recommendations

- **Recommended Structural Material:** **PC-CF** (used for the reference build — high stiffness, low warp, `~110 °C` heat deflection, zero creep under 4× 3.5" drive weight) or **PETG-CF / PETG**.
- **Avoid PLA and Unfilled ASA/ABS:**
  - **Do NOT use PLA** for load-bearing panels (`01`, `02`, `04`, `06`): four 3.5" HDDs weigh `~2.6–2.8 kg` plus the aluminum cage, and continuous warm air near the drives and passive 250 W GaN PSU sits close to PLA's `~55–60 °C` glass transition, causing creep and warping over time.
  - **Avoid unfilled ASA / ABS:** the main chassis footprint (`228 × 199 mm`) is large enough that unfilled ASA/ABS is prone to corner warping and dimensional shrinkage unless printed in an actively heated chamber. Carbon-fiber filled PC-CF or PETG-CF prints flat and dimensionally accurate.
- **Slicer Baseline (`0.4 mm` nozzle):**
  - Layer height: `0.25 mm` structural (or `0.20 mm`)
  - Perimeters: **4–5 walls** (critical for reliable direct-thread M3/M5 screw engagement)
  - Infill: `20–25%` Gyroid or Grid
  - Skirt / Brim: `0` (not needed on textured PEI / satin sheets with PC-CF or PETG-CF)
- **Support Note (`03_RearComputePlate.3mf`):** Enable **build-plate-only supports** (`snug` or `grid`, `dont_support_bridges = 0`) beneath the recessed inside filter pocket and `0.8 mm` fascia skirt. `snug` supports work well in PC-CF when contact Z-distance is tuned for clean release; `grid` supports are an easy alternative if your profile bonds too tightly.
- **Light Guide & Single-Extruder Printers (`04_UpperWallFrame_MultiMaterial.3mf`):** This 3MF packs two interlocked bodies (`04a_UpperWallFrame` and `04b_LightGuide`). On a toolchanger or MMU printer, assign PC-CF to `04a` and **Clear PETG at 100% infill** (mandatory — lower infill creates internal air voids and pattern lines that block light transmission) to `04b`. On a single-extruder printer, assign both bodies to the same opaque filament (the front bezel remains flush and closed without the light pipe). Note that the front LCD window spans a `97.6 mm` horizontal bridge; add paint-on bridge support if your PC-CF profile sags on long bridges.

---

## Dust-Filter Mesh Cutting Guide

Print [`output/stencils/dust-filter-stencils-letter-1to1.pdf`](output/stencils/dust-filter-stencils-letter-1to1.pdf) at **100% scale ("Actual Size" / no fit-to-page)** on US Letter paper and verify the `100.0 mm` calibration ruler before cutting your PVC dust mesh (`0.3–1.0 mm` thick; `0.4 mm` for filter #8).

| # | Enclosure Location | Cut Dimensions (mm) | Installation |
|---|---|---|---|
| 1 | Top Lid (`05`) | `183.5 × 147.0` | Seated in underside recess; secure with thin double-sided tape or adhesive |
| 2 | Rear Compute Plate (`03`) | `141.5 × 29.0` | Seated in inside recess; secure with thin double-sided tape or adhesive |
| 3 | Upper Left GPU Wall (`04a`) | `143.5 × 76.5` | Top-loading internal U-channel pocket |
| 4 | Upper Right Wall (`04a`) | `152.0 × 76.5` | Top-loading internal U-channel pocket |
| 5 | Lower Left HDD Wall (`01`) | `140.0 × 109.0` | Top-loading internal U-channel pocket |
| 6 | Lower Front-Right PSU Wall (`01`) | `34.0 × 109.0` | Top-loading internal U-channel pocket |
| 7 | Lower Right PSU Wall (`01`) | `148.0 × 80.5` | Top-loading internal U-channel pocket (above PSU) |
| 8 | Rear 80 mm Fan Overlay (`08`) | `81.0 × 81.0` (`17.0 mm` 45° corner cuts) | Clamped behind `08_RearFanFilterOverlay` (`0.4 mm` mesh) |

*(The floor intake slots beneath the HDPLEX PSU are intentionally unfiltered for unrestricted passive chimney convection.)*

---

## Step-by-Step Assembly Instructions

*(These 10 steps match the interactive **Step by step** walkthrough inside `output/viewer/index.html`.)*

1. **Prepare Lower Base (`01`):** Bolt the 4× TPU feet (`07a_Foot_TPU`) to the underside using standard DIN 912 `M3 × 8 mm` screws self-tapping into the `Ø2.7 mm` floor pilots (bolt heads sit `2.0 mm` recessed inside the `5.0 mm` foot counterbores with `0.0 mm` nominal internal floor protrusion; *revised `9.0 mm` foot is CAD-verified, not yet test-printed*). Seat the 2× TPU anti-vibration rails (`07b_HDDRails_x2_TPU`) on the left floor bay, and slide dust filters **#5, #6, and #7** down into their top-loading internal pockets.
2. **Install PSU & AC Inlet:** Tilt/angle the HDPLEX 250W GaN PSU past the upper Mid-Plane corner bosses and seat it flat on the right floor ribs with DC connectors pointing upward (`+Z`). Bolt `06_PSUClamp` across the PSU with 2× `M3 × 8 mm` screws. Mount the IEC 320 C14 AC inlet to the lower rear wall with 2× `M3 × 8 mm` screws (`~0.8 mm` internal tip protrusion clears the PSU and wiring) and connect/insulate the HDPLEX AC pigtail.
3. **Install 4-Bay Hot-Swap Drive Cage:** Slide the SilverStone FS304-12G cage straight in from the front atop the TPU rails until it seats flush against the rear stoppers (front bezel flush at `Y = 0`, rear `80 mm` fan housing flush at `Y = 199 mm`). Secure with 1× `M3 × 8 mm` screw through the internal divider wall using a stubby or ball-end hex key. Connect SATA power (from PSU) and the 4× slim SATA data cables to the backplane, routing them up through the open-top rear trough above the fan box.
4. **Mount Rear Fan Filter Overlay (`08`):** Remove the 4 factory `M2.5` countersunk Phillips screws from the FS304-12G rear `80 mm` fan, place octagonal dust filter **#8** (`81 × 81 mm`, `17 mm` corner trims) inside the recess of `08_RearFanFilterOverlay`, align the overlay across the rear cutout seam, and reinstall the 4 `M2.5` screws flush *(the `1.3 mm` overlay reduces effective screw reach by `~1.05 mm`; confirm solid thread engagement before tightening)*.
5. **Install Mid-Plane Deck (`02`):** Pull the ATX 24-pin, 8-pin EPS, and slim SATA cables up through the right cable chase. Lower `02_MidPlane` onto the Lower Base and fasten with 4× `M5 × 12–16 mm` screws plus 1× front-left `M3 × 8 mm` screw (recessed flush).
6. **Mount Motherboard, CPU Cooler & Wi-Fi Plug (`09`):** If not using Wi-Fi antennas, press `09_WiFiHolePlug_TPU` into the unused figure-8 `11AX WIFI` cutout on the B550I I/O shield. Install CPU, RAM, M.2 SSD(s), and Noctua NH-L9a-AM4 cooler on the bench, then lower the motherboard onto the `8.0 mm` integrated Mid-Plane standoffs and fasten with 4× `M3 × 8 mm` screws.
7. **Install Upper Wall Frame (`04`) & Front Electronics:** Slide dust filters **#3 and #4** into the left and right top-loading pockets. **Before mounting the front switches or PCIe card**, lower `04_UpperWallFrame_MultiMaterial` shifted `~2 mm` forward (`-Y`) so the Clear PETG light-guide pickup lip clears the front edge of the motherboard PCB, slide it rearward onto the Mid-Plane seat, and fasten all 4 bottom mounting tabs with 4× `M3 × 8 mm` screws *(fastening first keeps straight hex-driver access clear above the front-right tab before the `16 mm` power switch is installed)*. Then thread the `12 mm` and `16 mm` illuminated switches with their rear lock nuts (`F_PANEL`), bolt the 2004A 20×4 LCD to the 4 front bosses with 4× `M3 × 8 mm` + `5 mm` spacers under the screw heads (or `4× M3 × 4 mm` + `0.5–1.0 mm` M3 washers for positive clamping margin), drop the Waveshare RP2040-Zero into its U-channel shelf directly above the light guide, and wire internal USB 2.0 and I²C *(use a bidirectional `3.3 V ↔ 5 V` I²C level shifter if the LCD backpack is `5 V` — see Safety Notes)*.
8. **Drop in Low-Profile PCIe Card & Connect Cables:** Drop your low-profile GPU/HBA/NIC straight down through the open top of the Upper Wall Frame and seat it firmly into the PCIe x16 slot *(the Mid-Plane deck cutout provides clearance for extra-long bracket tongues; standard PCI-SIG LP tongues terminate above the `8.0 mm` standoffs and the card locks rigidly via the rear L-bracket screw in Step 9)*. Connect 24-pin ATX, 8-pin EPS, and the 4× slim SATA data cables to the motherboard.
9. **Install Rear Compute Plate (`03`):** Place dust filter **#2** into the inside recess of `03_RearComputePlate` and secure it with thin double-sided tape or adhesive. Slide the plate straight forward (`-Y`) over the installed GPU bracket and motherboard I/O shield, fasten with 4× rear `M3 × 8 mm` screws, and drive 1× `M3 × 8 mm` screw upward from below through the GPU L-tab into the external boss.
10. **Install Top Lid (`05`):** Place dust filter **#1** into the underside recess of `05_TopLid` and secure it with thin double-sided tape or adhesive. Seat the Top Lid on the Upper Wall Frame and fasten with 4× `M3 × 8 mm` DIN 912 socket head cap screws (heads sit sub-flush).

---

## Safety, Thermal & EMI Notes

- **Mains AC Wiring:** Ensure all AC connections between the IEC 320 C14 inlet and the HDPLEX 250W GaN PSU are properly crimped/soldered and fully insulated (heat-shrink tubing or insulated crimp sleeves) with protective earth properly connected.
- **LCD I²C Voltage Compatibility (RP2040-Zero + 2004A):** RP2040 GPIO pins are **`3.3 V`-only** (absolute max `IOVDD + 0.5 V`). Standard 2004A LCD modules with PCF8574 I²C backpacks run at `5 V` (typically requiring `≥ 3.5 V` `V_IH` and pulling `SDA`/`SCL` up to `5 V`). Use a **bidirectional `3.3 V ↔ 5 V` I²C level shifter** between the RP2040-Zero and a `5 V` backpack, or verify your backpack is explicitly `3.3 V`-compatible before wiring.
- **Fire & Thermal Safety:** 3D-printed thermoplastics do not match the flame resistance of steel server enclosures. Use a fully enclosed safety-certified power supply, keep all intake/exhaust vents unobstructed, clean dust filters periodically, and do not operate inside a sealed unventilated cabinet.
- **EMI / Grounding:** A plastic enclosure provides no RF/EMI shielding or chassis ground plane; electrical grounding relies on the PSU ground return and motherboard power cables.

---

## Regenerating Outputs from Parametric Source

Edit [`params.toml`](params.toml) to customize dimensions, tolerances, or hardware cutouts, then regenerate any or all artifacts using either **plain Python** (no Nix required) or **Nix flake targets**:

### Option A: Standard Python (No Nix Required)

```bash
# One-time setup: create local Python virtualenv with CadQuery 2.8.0 + NumPy
./scripts/run_cq.sh --setup

# 1. Regenerate all 10 print-ready 3MF files (runs full B-Rep collision & manifold audit)
./scripts/run_cq.sh scripts/generate_3mf.py

# 2. Regenerate individual STEP parts + enclosure & full STEP assemblies
./scripts/run_cq.sh scripts/generate_step.py

# 3. Regenerate the offline interactive 3D HTML viewer
./scripts/run_cq.sh scripts/generate_viewer.py

# 4. Regenerate 1:1 US Letter dust-filter cutting stencils PDF (pure Python stdlib)
python3 scripts/generate_stencils.py
```

### Option B: Nix Flake Targets

```bash
# Enter dev shell with Python 3.12 and OpenCASCADE runtime libraries preconfigured
nix develop

# One-time CadQuery venv setup, then run individual or combined targets
nix run .#setup
nix run .#3mf        # Generate all 10 print-ready 3MF files
nix run .#step       # Generate individual + assembly STEP files
nix run .#viewer     # Generate offline interactive 3D HTML viewer
nix run .#stencils   # Generate 1:1 dust-filter stencils PDF (no venv required)
nix run .#all        # Regenerate all deliverables above

# Pure sandboxed builds & verification checks (no venv required)
nix build .#stencils
nix flake check -L
```

To regenerate the Blender Cycles studio renders (`output/renders/*.png`):

```bash
./scripts/run_cq.sh scripts/export_render_meshes.py --out-dir /tmp/nas-render-meshes
blender --background --python scripts/render_views.py -- /tmp/nas-render-meshes output/renders
rm -rf /tmp/nas-render-meshes
```

---

## Licensing

This repository uses a standard dual hardware/code open-source license structure fully compatible with **Printables.com**:

- **3D Models, 3MF, STEP, Renders, Stencils & Documentation (`output/3mf/`, `output/step/`, `output/renders/`, `output/stencils/`, `params.toml`, `README.md`, and the 3D mesh data embedded in `output/viewer/index.html`):** Licensed under **Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)** — see [`LICENSE-HARDWARE`](LICENSE-HARDWARE). You are free to print, share, and remix with attribution under the same license.
- **Parametric CAD Scripts & Tooling (`cad/`, `scripts/`, `flake.nix`):** Licensed under the **MIT License** — see [`LICENSE`](LICENSE).
- **Third-Party Viewer Components (`third_party/` and the JavaScript/CSS viewer runtime bundled inside `output/viewer/index.html`):**
  - [`hwkit`](https://codeberg.org/AlexanderSidorenko/hwkit) viewer runtime (`third_party/hwkit/`): Copyright 2026 Alexander Sidorenko, licensed under **MIT OR Apache-2.0** (see [`third_party/hwkit/UPSTREAM.md`](third_party/hwkit/UPSTREAM.md)).
  - Three.js r128 & OrbitControls (`third_party/three/`): Licensed under **MIT** (see [`third_party/three/LICENSE`](third_party/three/LICENSE)).
