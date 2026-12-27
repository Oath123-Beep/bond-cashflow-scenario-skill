version 18
* Nominal coupon years use NoLeap. Discount clock chosen per scenario.
import delimited "inputs/pricing.csv", clear varnames(1) asdouble
assert _N==17
isid id
gen double s = daily(settle,"YMD")
assert !missing(s,refdirty,refbp,refacc,refdur,refclean)
gen double cp = cond(bond1,1.88,1.85)
gen double prev = mdy(cond(bond1,7,12),cond(bond1,30,11),year(s))
replace prev = mdy(month(prev),day(prev),year(prev)-1) if s<prev
gen double acc = cp*((s-prev-(prev<td(29feb2028) & s>=td(29feb2028)))/365-ex)
gen double dirty=0
gen double wt=0
forvalues j=1/3 {
    gen double pay`j' = mdy(cond(bond1,7,12),cond(bond1,30,11),2025+`j')
    replace pay`j' = pay`j' + 2 if dow(pay`j')==6
    replace pay`j' = pay`j' + 1 if dow(pay`j')==0
    gen double time`j'=max(0,(pay`j'-s-nl*(s<td(29feb2028) & pay`j'>=td(29feb2028)))/365)
    gen double cf`j'=(cp+100*(`j'==3))*(pay`j'>s & !(ex & pay`j'==s+1))
    replace dirty=dirty+cf`j'/1.02^time`j'
    replace wt=wt+time`j'*cf`j'/1.02^(time`j'+1)
}
gen double clean=dirty-acc
gen double dur=wt/dirty
* Invert the archived dirty price rather than substituting the given 2% yield.
gen double lo=-0.2
gen double hi=0.4
gen double y=.
gen double pv=.
quietly forvalues k=1/62 {
    replace y=(lo+hi)/2
    replace pv=cf1/(1+y)^time1+cf2/(1+y)^time2+cf3/(1+y)^time3
    replace lo=y if pv>refdirty
    replace hi=y if pv<=refdirty
}
gen double bp=y*10000
foreach key in acc clean dirty dur bp {
    gen double err`key'=abs(`key'-ref`key')
    assert err`key' <= cond("`key'"=="bp",.01,.0001)
    quietly summarize err`key', meanonly
    display "maximum |difference| `key' = " %12.5g r(max)
}
keep id bond1 settle ex nl acc clean dirty dur bp err*
sort id
export delimited using results/pricing.csv, replace
display "PASS pricing: 17 rows x 5 measures (one overlapping case)"

