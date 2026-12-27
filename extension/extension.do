version 18
if c(changed) {
    display as error "Save current data first. Run in a fresh session."
    exit 4
}
tempfile prices
clear
set more off
set type double
set obs 100
gen double h1=real(word("0 .05 .10 .15 .40 .50 .78 .79 .80 1", 1+floor((_n-1)/10)))
gen double h2=real(word("0 .05 .10 .15 .40 .50 .78 .79 .80 1", 1+mod(_n-1,10)))
gen double initial=2500
gen str8 panel="price"
save "`prices'", replace
clear
set obs 20002
gen double initial=(245000+mod(_n-1,10001))/100
gen double h1=cond(_n>10001,.10,0)
gen double h2=h1
gen str8 panel="cash"
append using "`prices'"
foreach j in a b {
    gen double net`j'=round(40*cond("`j'"=="a",98-h2,98.5-h1)*100)-2000
    gen double feb`j'=round(100*initial)+185000-300000+net`j'-500000
    gen double aug`j'=feb`j'+cond("`j'"=="a",94000,86480)-115000
    gen double dec`j'=aug`j'+cond("`j'"=="a",177600,185000)-180000
    gen double gap`j'=max(0,-feb`j',-aug`j',-dec`j')
}
assert gapa==max(0,248400+round(h2*4000)-round(initial*100))
assert gapb==max(0,251520+round(h1*4000)-round(initial*100))
assert sign(gapa-gapb)==sign(round(4000*(h2-h1))-3120) if panel=="price"
assert gapb==0 if panel=="cash" & h1==0 & initial>=2515.20
assert gapb==1 if panel=="cash" & h1==0 & initial==2515.19
assert _N==20102
export delimited using "extensions.csv", replace
display "EXTENSION_PASS 20102"
exit, clear
