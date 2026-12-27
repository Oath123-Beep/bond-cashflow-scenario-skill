version 18
* Eight archived stresses, each with two sale choices. Derive parameter changes from scenario identifiers.
import delimited "inputs/cases.csv", clear varnames(1) asdouble
isid sc plan
assert _N==16
gen q=cond(sc==5,0,cond(inlist(sc,4,8),3000,4000))
gen double yld=cond(inlist(sc,6,8),1.025,1.02)
gen double t=(cond(plan,td(30jul2027),td(13dec2027))-td(26feb2027))/365
gen double u=(cond(plan,td(31jul2028),td(11dec2028))-td(26feb2027))/365
gen double c=cond(plan,1.88,1.85)
gen double ratio=(c/yld^t+(100+c)/yld^u)/(c/1.02^t+(100+c)/1.02^u)
gen double net=round(q*(98+.50*plan)*ratio*cond(inlist(sc,6,8),.95,1))-2000*(q>0)
gen double feb=net-365000
gen double cf1=round((50000-plan*q)*1.88)
gen double cf2=round((100000-(1-plan)*q)*1.85)
gen double balance2=cond(inlist(sc,2,3,8),-365000,feb)
gen double balance8=feb+(sc!=7)*cf1-115000
gen double balance12=feb+cf1+cf2-295000
gen double peak=max(0,-balance2,-balance8,-balance12)/100
gen double closing=max(0,balance12)/100
gen double owed=max(0,-balance12)/100
gen byte first=cond(balance2<0,2,cond(balance8<0,8,cond(balance12<0,12,0)))
gen double cumulative=(max(0,-balance2)+min(115000,max(0,-balance8))+min(180000,max(0,-balance12)))/100
replace net=net/100
assert abs(net-refnet)<1e-6 & abs(peak-refpeak)<1e-6 & abs(closing-refclose)<1e-6
assert abs(owed-refdue)<1e-6 & first==refdate & abs(cumulative-refsum)<1e-6
assert q==reffill & abs(peak-refbuffer)<1e-6
keep sc plan q net first peak cumulative closing owed
export delimited using results/eight_cases.csv, replace
display "PASS: 8 dated stress cases x 2 sale choices"

* Check whether a coarse grid conceals the four-yuan change.
clear
set obs 982802
gen byte tier=mod(_n-1,2)
gen int x=800+mod(floor((_n-1)/2),701)
gen int y=1500+floor((_n-1)/1402)
gen byte a=x<=1190-4*tier & x+y<=2966-4*tier
gen byte b=100*x<=113480-400*tier & 100*(x+y)<=298480-400*tier
gen byte both=a & b
gen byte onlya=a & !b
gen byte onlyb=b & !a
gen byte neither=!a & !b
tempfile counts
tempname pf
postfile `pf' step tier points both onlya onlyb neither using "`counts'", replace
foreach w in 25 5 1 {
    foreach j in 0 1 {
        quietly count if tier==`j' & mod(x,`w')==0 & mod(y,`w')==0
        local n=r(N)
        assert `n'==(700/`w'+1)^2
        foreach var in both onlya onlyb neither {
            quietly count if tier==`j' & mod(x,`w')==0 & mod(y,`w')==0 & `var'==1
            local `var'=r(N)
        }
        post `pf' (`w') (`j') (`n') (`both') (`onlya') (`onlyb') (`neither')
    }
}
postclose `pf'
use "`counts'", clear
assert points==both+onlya+onlyb+neither
assert both==287 & onlya==25 & onlyb==14 if step==25
gen double share_a=(both+onlya)/points
gen double share_b=(both+onlyb)/points
export delimited using results/resolution.csv, replace
display "PASS: nested payment grids at 25, 5 and 1 yuan"

