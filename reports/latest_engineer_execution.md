# IC Design Agent - Daily Engineer Execution

- Date: 2026-12-16
- Generated: 2026-12-16T01:40:56+00:00
- Tasks executed: 5

## Evidence Classification

- AI_ANALYSIS: AI-generated engineering analysis.
- SIMULATION: EDA simulation was executed.
- VERIFIED: Simulation metrics were parsed and checked.
- NOT_VERIFIED: Verification evidence is incomplete.

---

## Task P02

- Project: PMI
- Domain: PMIC
- AI status: COMPLETED
- AI provider: GROQ
- Simulation status: NOT_VERIFIED
- Evidence level: NOT_VERIFIED

### AI Engineering Analysis

**PMI – Multi‑Rail PMIC**  
**Task P02 – Load‑Transient Overshoot Root‑Cause Analysis**  

---

## 1. Executive Summary
The load‑step transient of a multi‑rail PMIC is showing excessive voltage overshoot and prolonged settling time.  The objective of this task is to **compare the influence of load‑step amplitude, slew‑rate (edge‑rate), output‑capacitor value (Cout) and its ESR, and the regulator’s control‑loop response**.  The deliverable is a quantitative comparison (ΔV, settling time, peak load‑current) for the baseline design and for proposed improvements, together with a clear test‑condition definition.  

Because no silicon netlist, PDK, or measured data have been supplied, **silicon‑level verification cannot be performed at this stage**.  All numerical results that are not taken from existing data are marked **NOT VERIFIED** and should be obtained by the verification team later.

---

## 2. Engineering Analysis  

### 2.1 Problem Statement (Verified Fact)  
- During a sudden increase (or decrease) of load current on one of the output rails, the measured output voltage exhibits:  
  - **Peak overshoot ΔVₚₖ** exceeding the specification (e.g., > 5 % of Vout).  
  - **Settling time** (time to return within ±1 % of Vnom) longer than the target (e.g., > 10 µs).  
- The regulator’s control loop is a type‑II/III compensator with a dominant pole set near the crossover frequency (f_c).  

### 2.2 Relevant Design Equations & Assumptions  

| Quantity | Equation (ideal) | Typical Assumptions |
|----------|------------------|---------------------|
| **Load‑step current** | ΔI_L = I_load,final – I_load,initial | Step is instantaneous unless limited by driver slew‑rate. |
| **Voltage overshoot (first‑order)** | ΔVₚₖ ≈ ΔI_L·(ESR + 1/(2π·f_c·C_out)) | Assumes linear small‑signal model, dominant‑pole compensation. |
| **Settling time (2‑nd order)** | t_s ≈ 4/(ζ·ω_n)  (≈ 4·τ_d for ζ≈0.7) | ζ = damping ratio, ω_n = natural frequency of the closed‑loop. |
| **Loop gain** | A_loop(s) = A_OL(s)·β(s) | A_OL(s) = open‑loop gain of error‑amp + power‑stage; β(s) = feedback factor. |
| **Phase‑margin requirement** | PM ≥ 45° – 60° | Guarantees adequate damping. |
| **Effective output capacitance** | C_eff = C_out + C_ESR·(1/ (2π·f)) | Frequency‑dependent due to ESR. |
| **Slew‑rate limitation of error‑amp** | SR_err ≥ (ΔV_err·2π·f_c) | Prevents loop‑delay induced peaking. |

*Assumptions are explicitly marked; they must be validated with the actual device models (e.g., error‑amp SR, power‑stage bandwidth, ESR vs. frequency).*

### 2.3 Likely Failure Mechanisms  

| Mechanism | How it creates overshoot/slow settle | Evidence needed |
|-----------|--------------------------------------|-----------------|
| **Insufficient output‑capacitance (C_out too low)** | Reduces the pole at 1/(2π·R_out·C_out) → higher loop gain at the load‑step frequency → voltage spikes. | Measured C_out (including PCB parasitics) and ESR vs. frequency. |
| **High ESR** | Adds a resistive zero that can reduce phase‑margin and creates a voltage drop proportional to ΔI_L·ESR. | ESR measurement at the relevant frequency (10 kHz–1 MHz). |
| **Control‑loop bandwidth too low** | Loop cannot react quickly enough; the load step is seen as a disturbance → overshoot governed by passive RC of C_out/ESR. | Bode plot of loop gain; crossover frequency f_c. |
| **Error‑amp slew‑rate limitation** | The error‑amp cannot follow the rapid change in V_fb, effectively adding a delay → phase‑margin loss → ringing/overshoot. | SR specification of the error‑amp; transient measurement of V_fb. |
| **Load‑step edge‑rate (driver limitation)** | If the load driver itself has a finite rise time, the effective ΔI_L·dI/dt may be lower, but the regulator may still see a high‑frequency component that excites the loop. | Scope trace of load‑current waveform. |
| **C_out bias derating (voltage‑dependent capacitance)** | Many ceramic caps lose capacitance under DC bias → effective C_eff smaller than nominal → higher overshoot. | Capacitance vs. DC bias curve (manufacturer data). |
| **Parasitic inductance on the output path** | Forms an LC resonance with C_out, causing ringing that appears as overshoot. | PCB layout extraction or S‑parameter measurement. |

### 2.4 Practical Engineering Workflow  

1. **Define Test Matrix** (baseline & candidate improvements)  
   - Load‑step amplitudes: 10 %, 30 %, 60 % of I_max.  
   - Edge‑rates: 0.5 µs, 1 µs, 5 µs (controlled by a programmable load).  
   - Cout values: nominal, –20 % (bias‑derated), +20 % (added parallel cap).  
   - ESR variants: nominal, +50 % (by adding series resistor).  

2. **Measure / Extract**  
   - **Cout vs. DC bias** and **ESR vs. frequency** (LCR meter, 0 V‑Vout bias).  
   - **Loop‑gain Bode** (network analyzer or built‑in test mode).  
   - **Error‑amp slew‑rate** (from data‑sheet or bench measurement).  

3. **Simulate** (if PDK available)  
   - **Transient SPICE** with measured C_out, ESR, and load‑step waveforms.  
   - **Small‑signal AC** to verify phase‑margin and crossover.  
   - **Monte‑Carlo** for component tolerances.  

4. **Silicon Validation** (once silicon is available)  
   - Apply the test matrix on the actual PMIC.  
   - Capture V_out, I_load, V_fb with ≥ 100 MS/s scope.  
   - Extract ΔVₚₖ, t_settle, peak I_load.  

5. **Data Analysis**  
   - Plot ΔVₚₖ vs. load‑step amplitude for each Cout/ESR combo.  
   - Correlate overshoot reduction with increased loop bandwidth or reduced ESR.  

6. **Iterate**  
   - Adjust compensation (e.g., add zero, change R_comp) to meet target PM.  
   - Re‑run steps 2‑5.  

7. **Document**  
   - Tabulate baseline vs. improved numbers (ΔV, t_settle, peak I).  
   - Provide “root‑cause” statement linking the dominant factor(s).  

### 2.5 Required Simulation / Measurement Evidence  

| Evidence | Purpose | Status |
|----------|---------|--------|
| **Cout (capacitance) vs. DC bias curve** | Quantify bias derating used in calculations. | NOT VERIFIED |
| **ESR vs. frequency** (up to ≥ 1 MHz) | Determine effective zero and damping. | NOT VERIFIED |
| **Loop‑gain Bode (gain & phase)** | Verify crossover frequency, phase‑margin, and locate dominant poles/zeros. | NOT VERIFIED |
| **Error‑amp slew‑rate measurement** | Confirm that SR is not limiting the transient response. | NOT VERIFIED |
| **Load‑step current waveform (edge‑rate)** | Provide actual dI/dt for simulation. | NOT VERIFIED |
| **Transient measurement (V_out, I_load, V_fb)** for each test point | Extract ΔVₚₖ, settling time, peak current. | NOT VERIFIED |
| **PCB parasitic extraction (L_out, R_out)** | Assess possible LC ringing contribution. | NOT VERIFIED |

If a PDK, SPICE models, or a netlist of the regulator core are available, they should be used for the SPICE transient runs; otherwise, **silicon‑level verification is unavailable** at this stage.

---

## 3. Design Risks  

| Risk | Impact if Unaddressed | Mitigation |
|------|----------------------|------------|
| **Under‑estimated ESR** (especially under temperature) | Larger ΔVₚₖ, possible over‑voltage stress on downstream blocks. | Measure ESR across temperature; consider low‑ESR caps or parallel caps. |
| **Bias‑derating of C_out not accounted** | Effective C_eff smaller → higher overshoot. | Use bias‑derated capacitance in simulation; add margin (e.g., 30 % extra C). |
| **Insufficient loop bandwidth** | Slow settling, possible regulation failure under dynamic load. | Re‑design compensation (add zero, increase R_comp). |
| **Error‑amp slew‑rate limit** | Phase‑margin loss, ringing. | Choose error‑amp with higher SR or add feed‑forward path. |
| **Parasitic inductance on output** | Resonant ringing that may be mis‑interpreted as overshoot. | Optimize PCB layout, add series damping resistor if needed. |
| **Inaccurate load‑step edge‑rate definition** | Simulation/measurement mismatch, leading to wrong conclusions. | Use programmable load with calibrated rise‑time; record waveform. |

---

## 4. Recommended Actions  

1. **Collect missing component data** (Cout bias curve, ESR vs. frequency, error‑amp SR).  
2. **Perform a baseline loop‑gain measurement** on the existing silicon (or on a reference board).  
3. **Run a parametric SPICE transient** using the measured C/ESR values and the defined load‑step waveforms.  
4. **Validate the model** by comparing a few measured transients with simulation; adjust model if necessary.  
5. **Iterate compensation**:  
   - If phase‑margin < 45°, increase crossover frequency or add a zero (e.g., series RC in feedback).  
   - If overshoot is dominated by ESR, select a lower‑ESR capacitor or add a parallel low‑ESR ceramic.  
6. **Re‑measure** the improved design under the same test matrix.  
7. **Document** the before‑/after comparison (ΔV, t_settle, peak I) and update the design specification.  

---

## 5. Required Verification Evidence  

| # | Evidence | Acceptance Criterion |
|---|----------|----------------------|
| 1 | Measured **C_out vs. Vbias** (at Vout nominal) | Minimum effective C_eff ≥ 1.2 × C_nom (to cover bias derating). |
| 2 | Measured **ESR(f)** up to 2 MHz | ESR ≤ 10 mΩ at the dominant transient frequency. |
| 3 | **Loop‑gain Bode** (gain crossover, phase‑margin) | f_c ≥ 0.5 × f_load_step (e.g., ≥ 100 kHz for 200 kHz load step) and PM ≥ 45°. |
| 4 | **Error‑amp SR** measurement | SR_err ≥ (ΔV_err·2π·f_c) with 20 % margin. |
| 5 | **Transient waveforms** for each test point (baseline & improved) | ΔVₚₖ ≤ 5 % of Vout, t_settle ≤ 10 µs (example spec). |
| 6 | **Peak load‑current** recorded during transients | ≤ I_max + 10 % (no over‑current protection trip). |
| 7 | **PCB parasitic extraction** (L_out, R_out) | L_out ≤ 5 nH, R_out ≤ 5 mΩ (to avoid LC ringing). |

All the above must be captured in a test report and attached to the design change request.

---

## 6. Missing Inputs  

| Item | Why needed | Current status |
|------|------------|----------------|
| **Exact output voltage (Vout) and nominal load current (I_nom)** | Determines required C_out, ESR, and loop‑gain targets. | NOT PROVIDED |
| **Target specifications for overshoot and settling time** (numeric limits) | Defines acceptance criteria. | NOT PROVIDED |
| **PDK / SPICE macro‑model of the regulator core** (error‑amp, power‑stage, internal compensation) | Enables accurate transient simulation. | NOT PROVIDED |
| **PCB stack‑up and trace geometry for the output node** | Needed for parasitic extraction (L,R). | NOT PROVIDED |
| **Temperature range of operation** | ESR and C_out vary with temperature; worst‑case analysis required. | NOT PROVIDED |
| **Load‑step driver capability (rise/fall time, impedance)** | To model the actual dI/dt seen by the regulator. | NOT PROVIDED |
| **Existing compensation network values (R_comp, C_comp, etc.)** | Baseline loop‑gain calculation. | NOT PROVIDED |

Until

### Simulation Result

```json
{
  "status": "NOT_ENABLED",
  "overall_status": "NOT_VERIFIED",
  "evidence_level": "NOT_VERIFIED",
  "message": "Simulation is disabled. Only AI engineering analysis was performed."
}
```

---

## Task A02

- Project: ANA
- Domain: Analog IC
- AI status: COMPLETED
- AI provider: GROQ
- Simulation status: NOT_VERIFIED
- Evidence level: NOT_VERIFIED

### AI Engineering Analysis

**ANA – Project “Analog Front‑End / OTA”**  
**Task A02 – Input‑referred Noise Budget**  

---

## 1. Executive Summary
The goal of Task A02 is to de‑compose the input‑referred noise of the OTA into the contributions of the **input differential pair**, the **load network**, and the **biasing branch**.  The deliverable is a table that lists, for each branch,  

* thermal‑noise and flicker‑noise components,  
* noise‑density spectra ( V/√Hz ) and the integrated (RMS) noise over the specified bandwidth, and  
* the definition of the integration limits and the reference input‑equivalent point.

Because no PDK, transistor‑level netlist, test‑bench, or measured data have been supplied, all quantitative results are **NOT VERIFIED**.  The report therefore focuses on the analytical framework, the assumptions that must be supplied, the workflow to obtain verified numbers, and the evidence that will be required for sign‑off.

---

## 2. Engineering Analysis  

### 2.1 Problem Definition
The OTA’s input‑referred noise determines the minimum detectable signal of the analog front‑end.  A noise budget must allocate the total allowable RMS noise (e.g., \< x µV RMS) among the three major noise sources:

| Branch | Typical noise mechanisms |
|--------|--------------------------|
| **Input pair** | Thermal noise of the transistors, flicker (1/f) noise of the MOSFETs, shot noise of bias currents |
| **Load** (active or passive) | Thermal noise of resistive loads or active‑load transistors, flicker noise if active |
| **Bias branch** | Noise of current‑source devices, reference‑voltage generators, and any series resistance in the bias network |

The analysis must provide **noise density** (V/√Hz) vs. frequency and **integrated RMS noise** over the design bandwidth (e.g., 10 Hz – 10 MHz).  The integration limits must be explicitly defined because flicker noise dominates at low frequency while thermal noise dominates at higher frequencies.

### 2.2 Relevant Design Equations & Assumptions  

| Symbol | Meaning | Typical Equation |
|--------|---------|------------------|
| \(k\) | Boltzmann constant (1.38 × 10⁻²³ J/K) | – |
| \(T\) | Absolute temperature (K) | – |
| \(R\) | Resistance (Ω) | – |
| \(g_m\) | Transconductance of MOSFET (S) | – |
| \(C_{ox}\) | Gate‑oxide capacitance per unit area (F/m²) | – |
| \(W/L\) | MOSFET geometry | – |
| \(K_f\) | Flicker‑noise coefficient (unit‑dependent) | – |
| \(γ\) | Excess‑noise factor for MOSFET (≈ 2/3 for long‑channel) | – |
| \(f\) | Frequency (Hz) | – |
| \(f_c\) | Corner frequency where 1/f = thermal noise | – |
| \(e_n^{th}\) | Thermal‑noise voltage density | \(e_n^{th}= \sqrt{4kTR}\) (for a resistor) <br>or \(e_n^{th}= \sqrt{ \frac{8kTγ}{g_m} }\) (for MOSFET) |
| \(e_n^{1/f}\) | Flicker‑noise voltage density | \(e_n^{1/f}= \sqrt{ \frac{K_f}{C_{ox}W L} \frac{1}{f} }\) (MOSFET) |
| \(e_{n,tot}^2(f) = e_{n,th}^2(f) + e_{n,1/f}^2(f)\) | Total input‑referred noise density | – |
| Integrated RMS noise | \(E_{n,RMS}= \sqrt{ \int_{f_{L}}^{f_{H}} e_{n,tot}^2(f) \, df }\) | – |

**Assumptions that must be supplied (or verified later):**

1. **Operating temperature** (e.g., 300 K).  
2. **Bias currents** for the input pair and bias branch (I_bias).  
3. **Transistor sizing** (W/L) and technology parameters (C_ox, K_f, γ).  
4. **Load type** (pure resistor R_L, active MOS load, or current‑mirror load) and its resistance value or equivalent small‑signal parameters.  
5. **Integration bandwidth** (f_L, f_H).  Typical for a front‑end: f_L = 10 Hz (to exclude DC drift) and f_H = 10 MHz (or the OTA’s unity‑gain bandwidth).  
6. **Definition of input‑equivalent point** (usually the differential input terminals, after any source degeneration).  

If any of the above are unknown, the derived numbers remain **NOT VERIFIED**.

### 2.3 Noise Contribution Breakdown (Analytical Form)

| Branch | Thermal‑noise term | Flicker‑noise term | Input‑referred expression |
|--------|-------------------|--------------------|----------------------------|
| **Input pair** | \(e_{n,th}^{in}= \sqrt{ \frac{8kTγ}{g_{m,in}} }\) (each transistor) → combined as \(\sqrt{2}\) for differential pair | \(e_{n,1/f}^{in}= \sqrt{ \frac{K_f}{C_{ox}W_{in}L_{in}} \frac{1}{f} }\) (each) → \(\sqrt{2}\) factor | \(e_{n,in}(f)=\sqrt{2\left(\frac{8kTγ}{g_{m,in}} + \frac{K_f}{C_{ox}W_{in}L_{in}}\frac{1}{f}\right)}\) |
| **Load** (resistive) | \(e_{n,th}^{L}= \sqrt{4kTR_L}\) reflected to the input by the gain of the OTA (≈ 1 for a unity‑gain buffer) | – (no 1/f for metal resistors) | \(e_{n,L}(f)=\sqrt{4kTR_L}\) |
| **Load** (active MOS) | Same form as input pair but with its own \(g_{m,load}\) and \(γ_{load}\) | Flicker term with its own \(K_f,W_{load},L_{load}\) | Same structure as input pair, scaled by the load‑to‑input gain |
| **Bias branch** | Noise of current source: \(e_{n,th}^{bias}= \sqrt{ \frac{8kTγ}{g_{m,bias}} }\) (referred through source‑degeneration) | Flicker of bias MOSFETs | Referred to input by the division ratio of the bias network (e.g., \(R_{bias}/(R_{bias}+R_{in})\)) |

The **total input‑referred noise density** is the root‑sum‑square (RSS) of the three branches:

\[
e_{n,tot}(f)=\sqrt{e_{n,in}^2(f)+e_{n,L}^2(f)+e_{n,bias}^2(f)}
\]

The **integrated RMS noise** over \([f_L,f_H]\) is obtained by evaluating the integral of the squared density.  Closed‑form solutions exist for the thermal part (linear in bandwidth) and for the flicker part (logarithmic term):

\[
E_{n,RMS}= \sqrt{ \underbrace{ \left( \sum_i e_{n,th,i}^2 \right) (f_H-f_L) }_{\text{thermal}} \;+\; \underbrace{ \left( \sum_i \frac{K_{f,i}}{C_{ox}W_iL_i} \right) \ln\!\left(\frac{f_H}{f_L}\right) }_{\text{flicker}} }
\]

All symbols with subscript *i* refer to the three branches.

### 2.4 Likely Failure / De‑gradation Mechanisms  

| Mechanism | How it impacts the noise budget |
|-----------|---------------------------------|
| **Process corner variation** (e.g., high‑\(V_T\) or low‑\(μ\)) | Alters \(g_m\) → changes thermal noise; also changes \(K_f\) → flicker noise variation. |
| **Temperature drift** | Thermal noise scales with √T; flicker coefficient may increase with temperature. |
| **Bias‑current instability** (e.g., supply ripple, reference drift) | Modulates \(g_m\) and introduces low‑frequency noise that can be mistaken for 1/f. |
| **Parasitic resistance in source degeneration** | Adds extra thermal noise not accounted for in the transistor model. |
| **Layout‑induced coupling** (substrate noise, crosstalk) | Can inject additional low‑frequency noise into the input node. |
| **Device aging / NBTI** | Shifts \(V_T\) → changes bias point → modifies both thermal and flicker contributions over product life. |

---

## 3. Design Risks  

| Risk | Description | Mitigation |
|------|-------------|------------|
| **Missing device‑level data** (W/L, bias currents, technology parameters) | Prevents quantitative noise budgeting; may lead to under‑ or over‑estimation of the noise floor. | Request complete PDK data sheet and design spec; perform a parametric sweep once data are available. |
| **Unspecified integration bandwidth** | The flicker contribution is highly bandwidth‑dependent; an incorrect f_L or f_H will invalidate the budget. | Define bandwidth early (e.g., based on system‑level signal‑of‑interest). |
| **Assuming resistive load when active load is used** | Active loads introduce additional flicker noise; ignoring it can cause a large error. | Verify load topology from schematic; include both thermal and flicker terms for active loads. |
| **Neglecting correlation between noise sources** | In some configurations (e.g., current‑mirror loads) noise sources are partially correlated, affecting RSS calculation. | Use circuit‑level noise simulation (e.g., Cadence SpectreRF) to capture correlation. |
| **No silicon verification** | Without measured data, the budget remains theoretical; silicon may reveal unforeseen noise sources (e.g., package parasitics). | Plan for silicon test‑chip with dedicated noise measurement pads. |

---

## 4. Recommended Engineering Workflow  

1. **Gather Missing Design Inputs** (see Section 6).  
2. **Create a SPICE netlist** of the OTA using the target PDK. Include:  
   * Accurate MOSFET models (including flicker parameters).  
   * Resistor values and any series parasitics.  
3. **Define the Noise Analysis Setup**  
   * Set temperature (e.g., 300 K).  
   * Specify the integration bandwidth (f_L, f_H).  
   * Choose analysis type: *Noise* (AC) for density; *Noise* (Transient) for integrated RMS.  
4. **Run Corner Simulations** (TT, SS, FF, and temperature corners). Capture worst‑case noise density curves.  
5. **Extract Branch Contributions**  
   * Use *noise source* statements or *.noise* directives to isolate each branch (input pair, load, bias).  
   * Export data to CSV for post‑processing.  
6. **Post‑process** (MATLAB/Python) to compute:  
   * Thermal vs. flicker components (fit 1/f slope).  
   * Integrated RMS noise per branch and total.  
7. **Create the Noise‑Budget Table** (see template below).  
8. **Validate with Silicon** (if a test chip is available):  
   * Perform a low‑noise measurement (e.g., using a spectrum analyzer with a low‑noise pre‑amp).  
   * Compare measured density to simulated curves; adjust models if necessary.  
9. **Iterate** sizing of input pair and load to meet the allocated noise budget while respecting other specs (gain, bandwidth, power).  

---

## 5. Required Verification Evidence  

| Evidence | Purpose | Typical Method |
|----------|---------|----------------|
| **Noise‑density simulation plots** (total and per‑branch) | Show frequency‑dependent contributions; verify analytical formulas. | Cadence SpectreRF `.noise` sweep; export to .txt. |
| **Integrated RMS noise values** (per branch, total) | Confirm that the budget meets system‑level requirement. | Numerical integration of simulated density (or built‑in SpectreRF `total_noise` output). |
| **Process‑corner sweep results** | Demonstrate worst‑case noise performance. | Run TT, SS,

### Simulation Result

```json
{
  "status": "NOT_ENABLED",
  "overall_status": "NOT_VERIFIED",
  "evidence_level": "NOT_VERIFIED",
  "message": "Simulation is disabled. Only AI engineering analysis was performed."
}
```

---

## Task A03

- Project: ANA
- Domain: Analog IC
- AI status: COMPLETED
- AI provider: GROQ
- Simulation status: NOT_VERIFIED
- Evidence level: NOT_VERIFIED

### AI Engineering Analysis

**ANA – Analog Front‑End / OTA**  
**Task A03 – CMFB Startup 與 Common‑Mode Settling**  

---  

## 1. Executive Summary
The purpose of Task A03 is to verify that the **Common‑Mode Feedback (CMFB) loop** of the OTA starts correctly, reaches the prescribed common‑mode voltage, and settles within the required time without excessive overshoot.  The deliverable is a set of **startup transient** and **settling‑time** results together with the measured/ simulated **common‑mode target**, **overshoot**, and an assessment of the loop polarity, compensation, and load‑dependence.  

Because the project description does **not** provide a PDK, schematic/netlist, test‑bench, or measured silicon data, **silicon‑level verification cannot be performed at this stage**.  The report therefore focuses on the engineering methodology, required inputs, likely failure mechanisms, and a concrete verification plan that the design team can follow once the missing data become available.

---  

## 2. Engineering Analysis  

### 2.1 Engineering Problem (What we must prove)
| Requirement | Description |
|-------------|-------------|
| **CMFB Loop Startup** | The CMFB circuit must detect the initial output common‑mode error after power‑up and drive the tail/current‑mirror bias until the OTA output common‑mode reaches the target value (V<sub>CM,tar</sub>). |
| **Common‑Mode Settling** | After a step change in load, bias, or input, the OTA output common‑mode must settle to within ±ΔV<sub>CM,spec</sub> of the target within a specified settling time (t<sub>settle</sub>) and with overshoot ≤ O<sub>max</sub>. |
| **Polarity & Compensation** | The CMFB loop polarity must be correct (negative feedback) and the loop must be compensated to avoid ringing or instability, especially under varying load capacitance/ resistance. |
| **Load‑Dependence** | The loop gain and bandwidth must remain adequate for the full range of output loads (e.g., 1 kΩ – 10 kΩ, C<sub>L</sub> = 0 – 10 pF). |

### 2.2 Relevant Design Equations & Assumptions  

| Symbol | Meaning | Typical Equation |
|--------|---------|------------------|
| **A<sub>CMFB</sub>(s)** | Open‑loop transfer function of CMFB | \(A_{CMFB}(s)=\frac{g_{m,CM}\,R_{CM}}{1+s/\omega_{p,CM}}\) |
| **g<sub>m,CM</sub>** | Transconductance of the CMFB error amplifier | \(g_{m,CM}= \frac{2I_{bias}}{V_{ov}}\) (assuming long‑channel MOS) |
| **R<sub>CM</sub>** | Effective resistance seen by the CMFB node (often a tail‑current source resistance) | \(R_{CM}=1/g_{ds,tail}\) |
| **ω<sub>p,CM</sub>** | Dominant pole of CMFB (usually at the output node of the error amp) | \(\omega_{p,CM}=1/(R_{CM}C_{CM})\) |
| **Loop Gain** | \(T(s)=A_{CMFB}(s)\,β\) where β is the feedback factor (≈ 1 for a voltage‑sensing CMFB) | |
| **Phase Margin (PM)** | Required ≥ 45° for robust startup & settling | \(\text{PM}=180°+∠T(jω_{gc})\) |
| **Settling Time (first‑order)** | \(t_{settle}=5/ω_{gc}\) for 1 % error | |
| **Overshoot (second‑order)** | \(M_p = e^{-\frac{πζ}{\sqrt{1-ζ^2}}}\) where ζ = damping ratio | |
| **Load‑dependent pole** | \(\omega_{p,load}=1/(R_{out}C_{L})\) | |

**Assumptions (to be validated later)**  

1. OTA output stage is a **class‑AB** push‑pull with a **dominant pole** at the output node.  
2. CMFB error amplifier is **single‑ended** with a **dominant pole** well‑below the OTA unity‑gain frequency (UGF).  
3. The **tail current source** can be modeled as a high‑impedance resistor (R<sub>tail</sub>) for small‑signal analysis.  
4. Process corners: **TT, SS, FF**; temperature range –40 °C → 125 °C.  
5. Load range: **R<sub>L</sub> = 1 kΩ – 10 kΩ**, **C<sub>L</sub> = 0 – 10 pF**.  

### 2.3 Likely Failure Mechanisms  

| Failure Mode | Cause | Symptom |
|--------------|-------|---------|
| **Incorrect CMFB polarity** | Error‑amp output polarity reversed, or tail‑current source wired opposite | Output common‑mode drifts to rail, no convergence, possible latch‑up |
| **Insufficient loop gain at startup** | Small bias current, high tail resistance, or excessive pole splitting | Long startup time, large overshoot, possible oscillation |
| **Pole‑zero cancellation failure** | Compensation network not tuned for load variation | Ringing, overshoot > O<sub>max</sub>, slower settling |
| **Load‑dependent pole moving into bandwidth** | Large C<sub>L</sub> or low R<sub>L</sub> reduces phase margin | Instability, sustained oscillation |
| **Bias‑current mismatch** | Process variation causing V<sub>CM</sub> offset | Steady‑state error > ΔV<sub>CM,spec</sub> |
| **Power‑up sequencing error** | VDD ramps too fast, causing the CMFB to latch before the OTA is functional | Startup failure, latch‑up |
| **Temperature drift** | g<sub>m</sub> and R<sub>ds</sub> change with temperature | Shift in V<sub>CM</sub>, altered settling time |

### 2.4 Practical Engineering Workflow  

1. **Collect Missing Design Data** (see Section 6).  
2. **Create a Verified Schematic / Netlist** in the target PDK (e.g., 65 nm CMOS).  
3. **Set Up a Parametric Testbench**  
   - Power‑up transient (0 → VDD) with realistic supply‑ramp (e.g., 10 V/µs).  
   - Apply a step change in load (R<sub>L</sub>, C<sub>L</sub>) after steady‑state is reached.  
   - Record V<sub>out,CM</sub>(t).  
4. **Small‑Signal AC Analysis**  
   - Sweep process/temperature corners.  
   - Extract loop gain, phase margin, dominant pole, and zero.  
5. **Monte‑Carlo / Corner Simulations** (≥ 1000 runs) to assess statistical spread of startup time, settling time, and overshoot.  
6. **Design Iteration**  
   - If PM < 45°, adjust compensation (add RC, Miller capacitor, or modify tail‑resistor).  
   - If startup gain insufficient, increase bias current or reduce tail resistance.  
   - Verify polarity by checking sign of error‑amp output vs. V<sub>CM</sub> error.  
7. **Post‑Layout Extraction** (RC‑extracted netlist) → repeat steps 3‑5.  
8. **Silicon Validation (when silicon is available)**  
   - Use on‑chip test points or built‑in self‑test (BIST) to capture startup/settling waveforms.  
   - Compare measured t<sub>startup</sub>, t<sub>settle</sub>, V<sub>CM,err</sub>, and overshoot against spec.  
9. **Documentation** – generate a **CMFB Startup & Settling Report** containing plots, tables, and a “pass/fail” matrix for each corner.  

### 2.5 Required Simulation / Measurement Evidence  

| Evidence | Description | Tool / Method |
|----------|-------------|---------------|
| **Startup Transient Plot** | V<sub>out,CM</sub>(t) from power‑up to steady‑state, showing rise time, overshoot, and final value | Transient simulation (Spectre, HSPICE) or on‑chip oscilloscope capture |
| **Settling‑Time Plot** | V<sub>out,CM</sub>(t) after a load step, with markers for 1 %, 0.1 % error bands | Transient simulation; measurement with high‑speed probe |
| **Loop‑Gain Bode Plot** | | AC analysis (gain, phase, PM) at TT, SS, FF, and temperature extremes |
| **Monte‑Carlo Statistics** | Distribution of t<sub>startup</sub>, t<sub>settle</sub>, overshoot, V<sub>CM,err</sub> | Monte‑Carlo run (≥ 500 samples) |
| **Pole‑Zero Extraction** | Numerical values of dominant pole, zero, load‑dependent pole | Small‑signal analysis or pole‑zero extraction tool |
| **Polarity Check** | Sign of error‑amp output vs. V<sub>CM</sub> error (should be negative feedback) | DC sweep of V<sub>CM</sub> error, observe error‑amp output |
| **Temperature Sweep** | Verify that all metrics meet spec across –40 °C → 125 °C | Transient + AC at multiple temperatures |
| **Post‑Layout RC‑extracted Results** | Same set of plots after layout parasitics are added | Extraction + simulation flow |

All of the above **must be generated from the actual design data**; no fabricated numbers are presented in this report.

---  

## 3. Design Risks  

| Risk | Impact | Likelihood (Qual.) | Mitigation |
|------|--------|--------------------|------------|
| **Polarity error** | No convergence → functional failure | Medium | Early DC polarity check; include polarity flag in schematic review |
| **Insufficient phase margin** | Oscillation, long overshoot | High (common in CMFB) | Systematic compensation tuning; use pole‑zero placement formulas |
| **Load‑dependent instability** | Failure only under heavy load (worst‑case) | Medium | Simulate full load range; add load‑independent compensation (e.g., feed‑forward) |
| **Process‑temperature variation** | Drift of V<sub>CM</sub> target | Medium | Monte‑Carlo + corner analysis; consider bias‑temperature compensation |
| **Power‑up sequencing mismatch** | Startup latch‑up | Low | Define and verify supply‑ramp specifications; add power‑on reset for CMFB |
| **Model‑inaccuracy (no PDK)** | Simulation results not predictive of silicon | High (current state) | Obtain accurate PDK models before final verification; plan silicon test plan |

---  

## 4. Recommended Actions  

1. **Gather Missing Design Inputs** (see Section 6).  
2. **Build a First‑Pass Netlist** using the target PDK and include:  
   - OTA core, tail current source, CMFB error amp, compensation network, output load model.  
3. **Perform Polarity Verification** (DC sweep) before any transient simulation.  
4. **Run AC Small‑Signal Analysis** across all corners to confirm ≥ 45° phase margin and sufficient loop gain (> 20 dB) at the CMFB crossover frequency.  
5. **Implement a Baseline Compensation Scheme** (e.g., Miller capacitor C<sub>c</sub> at the error‑amp output) sized using the pole‑zero equations above.  
6. **Execute Power‑Up Transient Simulations** with realistic supply‑ramp; extract t<sub>startup</sub> and overshoot.  
7. **Apply Load Step Transients** (R<sub>L</sub>, C<sub>L</sub>) and record settling time.  
8. **Iterate Compensation / Bias** until all acceptance criteria are met in TT, SS, FF, and temperature extremes.  
9. **Proceed to Layout**; after routing, extract parasitics and repeat steps 3‑7.  
10. **Prepare a Silicon Test Plan** (once silicon is available) that includes on‑chip measurement points for V<sub>out,CM</sub>, CMFB error node, and supply‑ramp control.  

---  

## 5. Required Verification Evidence  

| # | Evidence | Acceptance Criterion | Status |
|---|----------|----------------------|--------|
| 1 | Startup transient waveform | t<sub>startup</sub> ≤ X ns (project‑specified) ; overshoot ≤ O<sub>max</sub> | NOT VERIFIED (no netlist) |
| 2 | Common‑mode settling after load step | t<sub>settle</sub> ≤ Y ns to within ±ΔV<sub>CM,spec</sub> ; overshoot ≤ O<sub>max</sub

### Simulation Result

```json
{
  "status": "NOT_ENABLED",
  "overall_status": "NOT_VERIFIED",
  "evidence_level": "NOT_VERIFIED",
  "message": "Simulation is disabled. Only AI engineering analysis was performed."
}
```

---

## Task A01

- Project: ANA
- Domain: Analog IC
- AI status: COMPLETED
- AI provider: GROQ
- Simulation status: NOT_VERIFIED
- Evidence level: NOT_VERIFIED

### AI Engineering Analysis

**工程報告 – OTA 補償與 Phase‑Margin Corner Review**  
*Project ANA – Analog Front‑End / OTA*  

---

## 1. Executive Summary
本報告針對任務 **A01 – OTA compensation 與 Phase‑Margin corner review** 進行系統性分析。目標是驗證在 **TT / SS / FF** 製程、**VDD min/nom/max** 以及 **Cload min/max** 條件下，OTA 的 **相位裕度 (PM) ≥ 60°** 與 **單位增益頻寬 (UGB) ≥ 20 MHz**。  
因目前未取得 **PDK 模型、電路 netlist、測試平台或實測資料**，所有結論均以已知的設計原則與假設為基礎，實際的數值驗證必須在提供上述資料後完成。  

---

## 2. Engineering Analysis  

### 2.1 問題說明  
- **核心問題**：Miller 補償（或其他補償技術）與零點 (zero) 位置、負載電容 (Cload) 以及供電電壓 (VDD) 的變化，會改變 OTA 的開迴路增益與相位特性，進而影響 **PM** 與 **UGB**。  
- **目標**：在所有製程與工作條件角落 (TT、SS、FF) 下，確保 **PM ≥ 60°**、**UGB ≥ 20 MHz**，且不違背功耗或線性度的其他系統限制。  

### 2.2 相關設計方程式與假設  

| 項目 | 方程式 / 參考 | 說明 | 假設 |
|------|--------------|------|------|
| **Miller 補償電容** \(C_c\) | \(f_{p2} \approx \frac{1}{2\pi R_{out} C_c}\)  (第二極點) | 產生低頻極點，與主極點形成相位延遲。 | 近似使用單一等效輸出阻抗 \(R_{out}\)。 |
| **補償零點** \(f_z\) | \(f_z = \frac{g_{m}}{2\pi C_c}\) (若使用 **Miller‑type** 零點) | 零點可抵消部分相位延遲，提高 PM。 | 零點位置受 \(g_m\) 與 \(C_c\) 影響，假設 \(g_m\) 隨 VDD 線性變化。 |
| **單位增益頻寬** (UGB) | \(UGB = \frac{g_{m}}{2\pi C_{c}}\) (對於單級 OTA) | 直接由跨導與補償電容決定。 | 只考慮主要補償電容，忽略次要寄生電容。 |
| **相位裕度** (PM) | \(PM = 180° - \phi_{OL}(f_{UGB})\) | \(\phi_{OL}\) 為開迴路相位，於 UGB 處測量。 | 只考慮兩個主要極點與一個零點。 |
| **負載電容效應** | \(f_{p,load} = \frac{1}{2\pi R_{out} (C_c + C_{load})}\) | 增加 Cload 會將第二極點往低頻移，降低 PM。 | 假設負載電容為純容性，無額外 ESR。 |
| **VDD 變化對 \(g_m\) 的影響** | \(g_m \propto \sqrt{I_{bias}} \propto \sqrt{V_{DD} - V_{th}}\) (長通道近似) | VDD 降低會減少跨導，降低 UGB。 | 假設偏置電流隨 VDD 調整，且不改變其他尺寸。 |

### 2.3 可能的失效機制  

| 機制 | 可能的根本原因 | 影響 |
|------|----------------|------|
| **PM 低於 60°** | - 補償零點位置過低 (靠近或低於第二極點) <br> - Cload 超過設計上限，導致第二極點提前 | 迴路振盪、增益峰值、相位抖動 |
| **UGB 低於 20 MHz** | - VDD 最小值導致 \(g_m\) 減少 <br> - 補償電容過大 (為了提升 PM 而犧牲 UGB) | 帶寬不足、響應延遲 |
| **製程 SS/FF 變化** | - SS 製程的閾值電壓上升、跨導下降 <br> - FF 製程的寄生電容較大 | 同上，且可能出現偏置電流不足或過大 |
| **偏置電流不穩** | - VDD 波動、電源噪聲、溫度漂移 | 影響 \(g_m\) 與相位特性，導致角落失效 |
| **寄生電容/電阻未考慮** | - 版圖佈局產生的金屬/介電寄生 <br> - 端接電阻 (ESR) | 可能在高頻產生額外極點，降低 PM |

### 2.4 推薦的工程工作流程  

1. **收集完整設計輸入**  
   - PDK 製程模型 (TT/SS/FF)  
   - OTA 版圖 netlist（含寄生提取）  
   - 測試平台腳本（AC、step‑response、Monte‑Carlo）  
   - VDD、Cload 範圍、偏置電流規格  

2. **建立基礎電路模型**  
   - 使用 Cadence Spectre / HSPICE 建立 OTA 原理圖，插入 **Miller 補償電容 \(C_c\)** 與 **補償零點電阻/電容**（若使用 RC‑zero）。  
   - 設定 **TT、SS、FF** 製程參數，分別跑 **DC、AC、瞬態** 仿真。  

3. **角落掃描 (Corner Sweep)**  
   - 變化 **VDD** (min/nom/max) 與 **Cload** (min/typ/max)。  
   - 針對每個角落，提取 **UGB**、**PM**、**相位曲線**。  

4. **參數優化**  
   - 若 PM < 60°：調整 **\(C_c\)**、**零點位置**（如加入 RC‑zero 或調整 \(R_z\)），或減少 **Cload**（版圖層面）  
   - 若 UGB < 20 MHz：減小 **\(C_c\)**、提升 **\(g_m\)**（增大寬度或偏置電流），或提升 **VDD**（在功耗允許範圍內）。  

5. **Monte‑Carlo / Process Variation 分析**  
   - 針對 **\(V_{th}\)**、**\(R_{out}\)**、**寄生電容** 進行統計仿真，確保 **> 95 %** 的樣本滿足 PM/UGB 目標。  

6. **版圖驗證**  
   - 完成 **DRC/LVS**，提取 **post‑layout parasitics**，重新跑角落與 Monte‑Carlo。  

7. **測試晶片驗證**  
   - 若已有矽樣片，使用 **Bode‑plot**、**step response** 取得實測 **PM、UGB**，與模擬結果比對。  

8. **文件化與交付**  
   - 整理 **TT/SS/FF**、**VDD min/nom/max**、**Cload min/max** 的 **PM/UGB 表**，標註每個條件是否符合專案門檻。  

### 2.5 必要的模擬或測量證據  

| 證據項目 | 目的 | 必要條件 |
|----------|------|----------|
| **AC Bode Plot** (每個角落) | 直接讀取 UGB、PM、相位曲線 | TT/SS/FF、VDD、Cload 全部組合 |
| **Step‑Response / Phase‑Margin Extraction** | 確認瞬態穩定性、過衝 | 同上 |
| **Monte‑Carlo 統計結果** | 量化製程變異對 PM/UGB 的影響 | 至少 1000 次抽樣 |
| **Post‑layout Parasitic Extraction** | 確認寄生對極點/零點的影響 | 提供版圖與提取檔案 |
| **Silicon Measurement (若有)** | 驗證模型與實際矽行為 | 測試板、測試儀器、校準資料 |

> **NOTE:** 目前 **未提供** PDK、netlist、測試平台或矽測量資料，故上述證據 **尚未驗證**，屬 **NOT VERIFIED**。

---

## 3. Design Risks  

| 風險 | 可能的根本原因 | 影響程度 | 緩解措施 |
|------|----------------|----------|----------|
| **PM 未達 60°** | 補償零點位置不當、Cload 超過預期、SS 製程跨導下降 | 高 | 重新調整 \(C_c\) 與 RC‑zero；在版圖上減少寄生電容 |
| **UGB 低於 20 MHz** | VDD min、\(C_c\) 過大、偏置電流不足 | 高 | 增加偏置電流、減小 \(C_c\)、提升 VDD（功耗允許範圍） |
| **製程變異導致失效** | SS/FF 製程模型不準確、寄生電容變化 | 中 | Monte‑Carlo + 製程角落驗證；若必要，加入自適應偏置電路 |
| **測試平台不完整** | 缺少自動化角落掃描腳本、量測校準不良 | 中 | 建立完整的測試腳本與校準流程 |
| **功耗超出規格** | 為提升 UGB 而過度增加偏置電流 | 低至中 | 在功耗與帶寬之間做 trade‑off，使用功率管理電路 |

---

## 4. Recommended Actions  

1. **取得缺失的設計輸入**  
   - 請提供 **PDK (TT/SS/FF) 模型**、**OTA netlist**、**版圖寄生提取檔**、**測試腳本**。  
2. **建立基礎仿真環境**（Spectre/HSPICE）並完成 **TT/SS/FF** 角落的 **AC/瞬態** 仿真。  
3. **執行 Cc 與零點掃描**，產生 **PM/UGB 表**，先行判斷是否滿足目標。  
4. **若不滿足**，依據上表的失效機制調整補償電容或偏置電流，並重新驗證。  
5. **完成 Post‑layout parasitic extraction**，再次跑角落與 Monte‑Carlo，確保版圖階段仍符合規格。  
6. **若已有矽樣片**，安排 **Bode‑plot** 與 **step‑response** 測試，與模擬結果比對。  
7. **文件化**：產出最終的 **PM/UGB 表**（含 TT/SS/FF、VDD、Cload），並在報告中標註每個條件是否符合 **≥ 60° / ≥ 20 MHz**。  

---

## 5. Required Verification Evidence  

| 證據 | 交付形式 | 狀態 |
|------|----------|------|
| TT/SS/FF、VDD、Cload 各角落的 **PM / UGB 表** | Excel / PDF | **NOT VERIFIED**（待仿真/測量） |
| AC Bode Plot（每個角落） | PNG / PDF | **NOT VERIFIED** |
| Step‑Response 觀測圖（過衝、settling time） | PNG / PDF | **NOT VERIFIED** |
| Monte‑

### Simulation Result

```json
{
  "status": "NOT_ENABLED",
  "overall_status": "NOT_VERIFIED",
  "evidence_level": "NOT_VERIFIED",
  "message": "Simulation is disabled. Only AI engineering analysis was performed."
}
```

---

## Task R03

- Project: RF
- Domain: RFIC
- AI status: COMPLETED
- AI provider: GROQ
- Simulation status: NOT_VERIFIED
- Evidence level: NOT_VERIFIED

### AI Engineering Analysis

**Engineering Report – PLL Phase‑Noise Budget (Task R03)**  
*Project RF – 5G RF Transceiver*  

---

## 1. Executive Summary
The goal of Task R03 is to develop a complete phase‑noise (PN) budget for the PLL that will be used in the 5 GHz‑band 5G RF transceiver. The budget must separate the contributions of the **reference oscillator**, **phase‑frequency detector / charge‑pump (PFD‑CP)**, **loop filter**, **voltage‑controlled oscillator (VCO)** and **frequency divider**. In addition, the report must provide:

* A **phase‑noise offset table** (‑dBc/Hz vs. offset) for each block.  
* The **integrated jitter** (rms) for the overall PLL under the defined reference‑condition.  
* A clear distinction between **in‑band** and **out‑of‑band** noise, and identification of **spurs** and **integration limits** (e.g., 10 kHz – 10 MHz).

Because no PDK, netlist, test‑bench, or measured silicon data were supplied, **silicon‑level verification is currently unavailable**. The deliverable therefore consists of a methodology, required inputs, and a verification plan that can be executed once the missing data are provided.

---

## 2. Engineering Analysis  

### 2.1 Problem Definition  
A PLL’s output phase‑noise determines the jitter and spurious performance of the 5 G transceiver’s carrier generation and LO distribution. The design must guarantee that the **total integrated jitter** meets the system‑level specification (typically < 5 ps rms for 5 G sub‑6 GHz carriers) while keeping spurs below the mask defined in the 3GPP/ITU‑R standards. To achieve this, each noise source in the PLL loop must be quantified, summed appropriately (considering the loop transfer function), and allocated to meet the overall budget.

### 2.2 Relevant Design Equations & Assumptions  

| Block | Typical Noise Source | Transfer Function (to PLL output) | Key Equation (approx.) |
|-------|----------------------|-----------------------------------|------------------------|
| **Reference** | Reference oscillator PN, \(L_{ref}(f)\) | Open‑loop gain \(G(s)\) → output PN = \(L_{ref}(f) \times |1/(1+G(j2\pi f))|^{2}\) | \(L_{out,ref}(f)=L_{ref}(f)\cdot\frac{1}{|1+G(j2\pi f)|^{2}}\) |
| **PFD/CP** | Quantization noise, charge‑pump current mismatch, flicker of CP | Same as reference (in‑band) | \(L_{out,PFD}(f)=\frac{K_{CP}^{2}}{2}\frac{I_{CP}^{2}}{(2\pi f)^{2}}\cdot\frac{1}{|1+G(j2\pi f)|^{2}}\) |
| **Loop Filter** | Thermal noise of resistors, flicker of active devices | Shaped by filter transfer \(F(s)\) | \(L_{out,LF}(f)=\frac{4kT R_{eq}}{V_{ctrl}^{2}}\cdot|F(j2\pi f)|^{2}\cdot\frac{1}{|1+G(j2\pi f)|^{2}}\) |
| **VCO** | Intrinsic VCO PN, \(L_{VCO}(f)\) | Multiplied by loop gain (outside loop bandwidth) | \(L_{out,VCO}(f)=L_{VCO}(f)\cdot|1+G(j2\pi f)|^{2}\) (outside loop BW) |
| **Divider** | Divider jitter/PN, division ratio \(N\) | Scales down by \(20\log_{10}N\) | \(L_{out,Div}(f)=L_{Div}(f)-20\log_{10}N\) (outside loop BW) |

**Assumptions (clearly marked):**  

* **A1 – Loop bandwidth (BW)**: 100 kHz – 200 kHz is typical for sub‑6 GHz 5 G PLLs. *[Assumption]*  
* **A2 – Reference frequency**: 100 MHz crystal oscillator (XO) with –150 dBc/Hz @ 10 kHz offset. *[Assumption]*  
* **A3 – Division ratio**: N = 40 (to generate 4 GHz LO). *[Assumption]*  
* **A4 – VCO PN model**: \(L_{VCO}(f)= -100\ \text{dBc/Hz} - 20\log_{10}(f/1\text{MHz})\) for \(f>1\text{MHz}\). *[Assumption]*  
* **A5 – CP current**: 10 µA nominal, mismatch ±5 %. *[Assumption]*  

All assumptions must be validated with actual design data (PDK, layout, measured reference).

### 2.3 Noise Integration & Jitter Calculation  

The **integrated rms jitter** over a frequency band \([f_{L}, f_{H}]\) is obtained from the single‑side‑band (SSB) phase‑noise spectrum:

\[
\sigma_{t,\text{rms}} = \frac{1}{2\pi f_{c}} \sqrt{2\int_{f_{L}}^{f_{H}} 10^{L_{out}(f)/10}\,df}
\]

where \(f_{c}\) is the carrier frequency (e.g., 3.5 GHz).  

* **In‑band**: typically 10 kHz – BW (where reference noise is suppressed).  
* **Out‑of‑band**: BW – 10 MHz (where VCO noise dominates).  

The integration limits must be aligned with the **system jitter budget** (e.g., 10 kHz – 10 MHz per 3GPP TS 38.104).  

### 2.4 In‑Band / Out‑Of‑Band & Spur Definition  

| Category | Frequency Range | Dominant Sources | Typical Mitigation |
|----------|----------------|------------------|--------------------|
| **In‑band** | 10 kHz – Loop‑BW | Reference, PFD/CP, LF thermal noise | Tight loop BW, low‑noise CP, high‑Q reference |
| **Out‑of‑band** | Loop‑BW – 10 MHz (or higher) | VCO flicker & white noise, divider jitter | High‑Q VCO, low‑noise buffer, careful divider design |
| **Spurs** | Discrete offsets (e.g., reference × N, supply‑rail harmonics) | PFD charge‑pump mismatch, supply noise, divider modulus switching | CP current matching, supply regulation, shielding, spread‑spectrum techniques |

---

## 3. Design Risks  

| Risk | Description | Potential Impact | Mitigation (pre‑silicon) |
|------|-------------|------------------|--------------------------|
| **R1 – Reference‑Oscillator Noise** | If the XO does not meet –150 dBc/Hz @10 kHz, in‑band jitter rises. | Failure to meet < 5 ps rms jitter. | Specify a high‑performance TCXO/OCXO; perform early phase‑noise measurement. |
| **R2 – Charge‑Pump Mismatch / PFD Dead‑Zone** | Mismatch creates 1/f‑type noise and spurs at multiples of reference. | Elevated low‑offset PN and spurious tones. | Layout matching, trim circuits, use of digital‑assist CP. |
| **R3 – Loop‑Filter Thermal Noise** | High‑value resistors generate excess white noise. | In‑band PN floor increase. | Use low‑noise poly‑Si resistors, increase filter order to reduce resistor values. |
| **R4 – VCO Phase‑Noise** | VCO flicker noise dominates out‑of‑band region. | Integrated jitter exceeds budget; spurs near carrier. | Optimize VCO tank Q, bias point, and use varactor with low 1/f. |
| **R5 – Divider Jitter Scaling** | Divider adds jitter that is divided down by N, but residual may still be significant. | Out‑of‑band PN bump. | Use low‑jitter digital dividers, add post‑divider buffer. |
| **R6 – Supply‑Noise Coupling** | Power‑rail ripple couples into CP, VCO, or divider. | Spurs at supply‑frequency multiples. | Dedicated low‑noise LDOs, on‑chip supply filtering, proper decoupling. |
| **R7 – Lack of Silicon Data** | No measured PN/VCO data → budget may be inaccurate. | Over‑ or under‑design, schedule risk. | Acquire silicon prototypes early; use calibrated models. |

---

## 4. Recommended Engineering Workflow  

1. **Define Specification Sheet**  
   * Carrier frequency, reference frequency, division ratio, loop‑bandwidth, integration limits, jitter budget, spur mask.  

2. **Collect Design Inputs** *(see Section 6)*  

3. **Model Each Block**  
   * Use vendor‑provided S‑parameter models for CP, PFD, LF components.  
   * VCO PN model from measured silicon (or from foundry’s PDK).  
   * Reference oscillator PN data sheet.  

4. **Analytical Phase‑Noise Budget**  
   * Apply the equations in §2.2 to compute each block’s contribution vs. offset.  
   * Plot the summed PN curve (analytical).  

5. **Monte‑Carlo / Corner‑Case Analysis**  
   * Vary key parameters (CP current mismatch, resistor values, VCO flicker coefficient) to assess worst‑case PN and jitter.  

6. **Pre‑Layout Simulation**  
   * **SpectreRF** (or Cadence Virtuoso RF) transient noise analysis for loop.  
   * **Periodic Steady‑State (PSS) + Periodic Noise (PNOISE)** to extract PN.  

7. **Layout & Parasitic Extraction**  
   * Extract post‑layout netlist, include package and bond‑wire models.  

8. **Post‑Layout RF Simulation**  
   * Repeat PSS/PNOISE with extracted parasitics.  

9. **Silicon Prototype Measurement** *(once silicon is available)*  
   * Use a phase‑noise analyzer (e.g., Agilent E5052B) to measure PN of the complete PLL and of individual blocks (reference, VCO, divider).  
   * Compute integrated jitter per the formula in §2.3.  

10. **Iterate**  
    * Compare measured vs. simulated; adjust models, loop filter, or component selection.  

11. **Documentation**  
    * Populate the **Phase‑Noise Offset Table** (see Appendix A template).  
    * Record integrated jitter values for the defined integration limits.  

---

## 5. Required Verification Evidence  

| Evidence | Description | Timing |
|----------|-------------|--------|
| **E1 – Reference Oscillator PN Plot** | Measured SSB PN (‑dBc/Hz) from 1 kHz to 10 MHz. | Early (spec‑freeze). |
| **E2 – CP / PFD Charge‑Pump Matching Test** | DC current‑matching histogram, 1/f noise measurement. | Pre‑layout. |
| **E3 – Loop‑Filter Thermal‑Noise Simulation** | Noise PSD of the filter (including resistor models). | Pre‑layout. |
| **E4 – VCO PN Characterisation** | Measured VCO PN vs. offset, including flicker corner. | Post‑silicon (first silicon). |
| **E5 – Divider Jitter Measurement** | Time‑interval error (TIE) or PN of the divider alone. | Post‑silicon. |
| **E6 – Full‑PLL PN Measurement** | SSB PN of the PLL output over 1 kHz‑10 MHz. | Post‑silicon. |
| **E7 – Integrated Jitter Calculation** | RMS jitter derived from measured PN (integration limits 10 kHz‑10 MHz). | Post‑silicon. |
| **E8 – Spur Spectrum** | Identify spurs > ‑80 dBc (or per spec) and correlate to sources. | Post‑silicon. |

*All measurements must be performed with calibrated equipment and under the same supply/temperature conditions defined in the specification.*

---

## 6. Missing Design Inputs  

| Item | Why Needed | Current Status |
|------|------------|----------------|
| **I1 – Reference oscillator specification** (frequency, phase‑noise data, temperature range) | Determines the in‑band noise floor and reference‑condition for integration. | **NOT PROVIDED** |
| **I2 – PFD/CP schematic and device sizing** (e.g., CP current, tail‑current source) | Needed to model quantization and flicker noise. | **NOT PROVIDED** |
| **I3 – Loop‑filter topology and component values** (R, C, order) | Determines filter transfer function and thermal noise contribution

### Simulation Result

```json
{
  "status": "NOT_ENABLED",
  "overall_status": "NOT_VERIFIED",
  "evidence_level": "NOT_VERIFIED",
  "message": "Simulation is disabled. Only AI engineering analysis was performed."
}
```

---

## Manager Review

Manager review unavailable.
