* ============================================================
* OTA PVT LOOP GAIN TESTBENCH TEMPLATE
* Variables are substituted by ota_pvt_sweep.py
* ============================================================

.title OTA Loop Gain $RUN_ID

* PDK process model
$MODEL_DIRECTIVE

* Supply and load parameters
.param VDD=$VDD
.param CLOAD=$CLOAD
.temp $TEMP_C

* ------------------------------------------------------------
* TODO: Insert your actual OTA transistor-level netlist here.
*
* Requirements:
* 1. Use VDD as the supply parameter.
* 2. Connect CLOAD to the actual OTA output.
* 3. Include the correct bias and common-mode conditions.
* 4. Create a valid loop-break / injection testbench.
* 5. The complex return ratio must be observable as v(loopgain).
*
* IMPORTANT:
* v(loopgain) must represent the actual return ratio.
* An arbitrary output-node voltage is NOT loop gain.
* ------------------------------------------------------------

* [INSERT OTA CIRCUIT AND LOOP-GAIN TESTBENCH]

.control
set noaskquit
set wr_singlescale
set wr_vecnames

* AC sweep
ac dec 100 1 1G

* Export frequency, real part and imaginary part
wrdata $OUTPUT_FILE real(v(loopgain)) imag(v(loopgain))

quit
.endc

.end

