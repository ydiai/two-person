
* ============================================================
* OTA PVT LOOP GAIN TESTBENCH
*
* File:
*   templates/ota_loopgain.cir.tpl
*
* Used by:
*   ic_agent/eda/ota_pvt_sweep.py
*
* Placeholders:
*   $RUN_ID
*   $MODEL_DIRECTIVE
*   $VDD
*   $CLOAD
*   $TEMP_C
*   $OUTPUT_FILE
*
* Output:
*   loopgain.csv
*
* IMPORTANT:
*   This is an integration template.
*   Insert the actual OTA transistor-level netlist and
*   a validated loop-break / return-ratio testbench.
* ============================================================

.title OTA Loop Gain PVT $RUN_ID

* ============================================================
* 1. PDK MODEL
* ============================================================

$MODEL_DIRECTIVE

* ============================================================
* 2. GLOBAL PARAMETERS
* ============================================================

.param VDD=$VDD
.param CLOAD=$CLOAD

.temp $TEMP_C

* ============================================================
* 3. POWER SUPPLY
* ============================================================

VDD_SRC vdd 0 DC {VDD}

* ============================================================
* 4. BIAS AND COMMON-MODE PARAMETERS
* ============================================================

* Replace these values with the actual OTA design values.
*
* VCM:
*   Input common-mode voltage.
*
* VBIAS:
*   OTA bias reference.
*
* IB:
*   OTA bias current.
*
* These are placeholders, not process-qualified values.

.param VCM={VDD/2}
.param VBIAS={VDD/2}
.param IB=10u

* Example bias source.
* Replace or remove according to the actual OTA architecture.

VBIAS_SRC vbias 0 DC {VBIAS}
IBIAS_SRC vdd bias  DC {IB}

* ============================================================
* 5. INPUT SOURCES
* ============================================================

* Differential input operating point.
*
* AC analysis uses zero AC input at the normal signal input.
* Loop injection must be performed at the validated
* feedback loop-break location.

VINP inp 0 DC {VCM} AC 0
VINN inn 0 DC {VCM} AC 0

* ============================================================
* 6. OTA TRANSISTOR-LEVEL CIRCUIT
* ============================================================

* ============================================================
* INSERT ACTUAL OTA CIRCUIT HERE
* ============================================================
*
* Required connections:
*
*   Supply:
*       vdd
*       0
*
*   Positive input:
*       inp
*
*   Negative input:
*       inn
*
*   Output:
*       out
*
*   Bias:
*       vbias
*       bias
*
* The OTA must be a real transistor-level circuit.
*
* Example:
*
*   XOTA inp inn out vbias vdd 0 OTA_CORE
*
*   .subckt OTA_CORE ...
*       Actual MOS transistor implementation
*   .ends OTA_CORE
*
* Do not use an arbitrary voltage source or behavioral
* gain block as a substitute for the actual OTA when
* claiming transistor-level PVT verification.
*
* ============================================================

* [INSERT ACTUAL OTA TRANSISTOR-LEVEL NETLIST]

* ============================================================
* 7. OUTPUT LOAD
* ============================================================

* Connect CLOAD to the actual OTA output.

CLOAD_OUT out 0 {CLOAD}

* Optional output DC load.
* Enable only if required by the real specification.
*
* RLOAD out 0 1Meg

* ============================================================
* 8. LOOP BREAK / RETURN RATIO TESTBENCH
* ============================================================

* IMPORTANT:
*
* The actual loop-break point depends on the OTA topology.
*
* For a single-ended voltage-feedback OTA:
*
*   1. Identify the feedback path.
*   2. Break the loop at a suitable low-loading point.
*   3. Preserve the correct DC operating point.
*   4. Insert an AC injection source.
*   5. Calculate the complex return ratio.
*
* For differential OTA, fully differential OTA, CMFB,
* nested feedback, or multiloop architectures, a simple
* single-ended voltage injection may be insufficient.
*
* The following nodes are INTERFACES only:
*
*   loop_in
*   loop_out
*   loopgain
*
* They must be connected to the real feedback loop.
*
* Do not connect loopgain to the output voltage directly.
*
* ------------------------------------------------------------
* PLACEHOLDER: VALIDATED RETURN-RATIO IMPLEMENTATION
* ------------------------------------------------------------

* Example only:
*
* VTEST loop_in 0 DC 0 AC 1
*
* Replace the example with a topology-correct
* loop-break and return-ratio measurement.
*
* The final implementation must generate:
*
*   v(loopgain) = complex return ratio
*
* The return-ratio sign and polarity must be verified.
*
* ============================================================
* 9. AC ANALYSIS
* ============================================================

.control

set noaskquit
set wr_singlescale
set wr_vecnames

* ------------------------------------------------------------
* 9.1 Operating Point
* ------------------------------------------------------------

op

* Save operating point.
write operating_point.raw

* ------------------------------------------------------------
* 9.2 AC Frequency Sweep
* ------------------------------------------------------------

* 100 points / decade
* 1 Hz to 1 GHz

ac dec 100 1 1G

* ------------------------------------------------------------
* 9.3 Return Ratio Export
* ------------------------------------------------------------

* Required format:
*
* Column 1: frequency
* Column 2: real(loopgain)
* Column 3: imag(loopgain)
*
* spice_parser.py should parse these three columns.

wrdata $OUTPUT_FILE real(v(loopgain)) imag(v(loopgain))

* ------------------------------------------------------------
* 9.4 Output Voltage Export
* ------------------------------------------------------------

* Optional output response for additional analysis.

wrdata ac_output.csv v(out)

* ------------------------------------------------------------
* 9.5 Operating Point Summary
* ------------------------------------------------------------

print v(out)
print v(inp)
print v(inn)
print v(vdd)

quit

.endc

* ============================================================
* 10. END OF NETLIST
* ============================================================

.end
