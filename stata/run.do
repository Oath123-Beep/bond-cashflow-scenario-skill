version 18
set more off
set varabbrev off
if c(changed) {
    display as error "Save current data first. Run in a fresh session."
    exit 4
}
capture mkdir results
capture erase results/PASS.txt
log using "results/validation.log", text replace name(check10)
display "Stata " c(stata_version) " - independent checks of v1.4.1"
do pricing.do
do ledger.do
do sensitivity.do
do robustness.do
display "PASS: all checks, including the marginal assertions."
log close check10
file open flag using results/PASS.txt, text write replace
file write flag "PASS. See validation.log for scope. Wind is checked separately." _n
file close flag

