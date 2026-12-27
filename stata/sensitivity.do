version 18
* plan 0 sells II; plan 1 sells I. Shift the discount rate of the rights sold.
* Apply a relative PV change to the supplied mid, not a market YTM estimate.
capture program drop reprice10
program define reprice10
    version 18
    tempvar t1 t2 c y base bumped
    gen double `t1'=(cond(plan,td(30jul2027),td(13dec2027))-td(26feb2027))/365
    gen double `t2'=(cond(plan,td(31jul2028),td(11dec2028))-td(26feb2027))/365
    gen double `c'=cond(plan,1.88,1.85)
    gen double `y'=1.02+shock/10000
    gen double `base'=`c'/1.02^`t1'+(100+`c')/1.02^`t2'
    gen double `bumped'=`c'/`y'^`t1'+(100+`c')/`y'^`t2'
    gen double gross=round((98+.5*plan)*40*`bumped'/`base'*100)
end
foreach mode in shock edge grid {
    clear
    if "`mode'"=="shock" {
        import delimited "inputs/shock.csv", clear varnames(1) asdouble
        assert _N==10
        gen shock=cond(plan,bp1,bp2)
    }
    if "`mode'"=="edge" {
        set obs 140002
        gen byte plan=_n>70001
        gen double shock=(mod(_n-1,70001)-20000)/100
    }
    if "`mode'"=="grid" {
        set obs 117740
        gen byte plan=mod(_n-1,2)
        gen byte tier=mod(floor((_n-1)/2),2)
        gen shock=50*(mod(floor((_n-1)/4),5)-2)
        gen double fee=real(word("0 10 15.20 20 30 40 50",1+mod(floor((_n-1)/20),7)))
        gen x=800+25*mod(floor((_n-1)/140),29)
        gen y=1500+25*floor((_n-1)/4060)
        isid x y plan tier shock fee
    }
    else {
        gen tier=0
        gen fee=20
        gen x=1150
        gen y=1800
    }
    reprice10
    gen double net=(gross-round(fee*100)-400*tier)/100
    gen double feb=round(net*100)-365000
    gen double aug=feb+94000-7520*plan-x*100
    gen double dec=aug+177600+7400*plan-y*100
    gen double gap=max(0,-feb,-aug,-dec)/100
    gen byte first=cond(feb<0,2,cond(aug<0,8,cond(dec<0,12,0)))
    assert !missing(gap,feb,aug,dec)
    if "`mode'"=="shock" {
        assert abs(net-refnet)<1e-7 & abs(gap-refgap)<1e-7 & first==datecode
        export delimited using results/shocks.csv, replace
    }
    if "`mode'"=="edge" {
        bysort plan (shock): assert gap>=gap[_n-1] if _n>1
        by plan: gen switchpt=gap>0 & gap[_n-1]==0
        by plan: keep if switchpt | switchpt[_n+1]==1
        assert _N==4
        assert round(shock*100)==cond(plan,-2783,2355)+(gap>0)
        assert abs(gap-.01)<1e-7 if gap>0
        keep plan shock net gap first
        export delimited using results/edges.csv, replace
    }
    if "`mode'"=="grid" {
        * A filled 4000 order loses 4 yuan with two tiers. Keep that spread constant under shocks.
        keep plan x y tier fee shock gap
        reshape wide gap, i(tier fee shock x y) j(plan)
        gen byte both=(gap0==0 & gap1==0)
        gen byte onlya=(gap0==0 & gap1>0)
        gen byte onlyb=(gap0>0 & gap1==0)
        gen byte neither=(gap0>0 & gap1>0)
        assert both+onlya+onlyb+neither==1
        assert _N==58870
        save results/grid.dta, replace
        collapse (sum) both onlya onlyb neither, by(tier fee shock)
        assert both+onlya+onlyb+neither==841
        export delimited using results/grid_summary.csv, replace
    }
}
program drop reprice10
* Payment-mix check at fixed totals. Signed balances in cents.
clear
set obs 12
gen byte tier=(_n>6)
gen double x=real(word("1150 1100 1150 1100 1138.80 1138.81",mod(_n-1,6)+1))

replace x=round(x*100)/100
gen double y=cond(mod(_n-1,6)<2,2950,2970)-x
gen double ga=max(0,round(x*100)-119000+400*tier,round((x+y)*100)-296600+400*tier)/100
gen double gb=max(0,round(x*100)-113480+400*tier,round((x+y)*100)-298480+400*tier)/100
assert abs(ga-gb)<1e-8 if round(x*100)==113880
assert ga<gb if round(x*100)==113881
export delimited using results/switch.csv, replace
* Split sale under limited depth. Step through one-cent fees charged once per bond.
clear
set obs 5001
gen double fee=(_n-1)/100
gen double feb=round((20*(98.45+97.95)-2*fee-3650)*100)
gen double aug=feb+round(48000*1.88)-115000
gen double dec=aug+round(98000*1.85)-180000
gen double gap=max(0,-feb,-aug,-dec)/100
assert (gap==0)==(_n<=1521)
keep if inlist(_n,1,1001,1521,1522,2001,2501)
keep fee gap
export delimited using results/split_fee.csv, replace
display "PASS: pricing shocks, 2 yield edges, paired grid, payment and fee thresholds"
* Cash return on positive balances only. No rounding before deadline checks.
* For positive r, 0.01 yuan is the reporting precision, not the decision rule.
clear
set obs 48
gen byte plan=mod(_n-1,2)
gen byte pair=1+mod(floor((_n-1)/2),4)
gen double x=cond(inlist(pair,1,3),1150,1100)
gen double y=cond(pair<3,2950,2970)-x
gen byte k=floor((_n-1)/8)
gen double rate=real(word("0 .01 .02 .021 .03 .",k+1))
gen double lower=0
gen double upper=.10
gen double bal=.
gen double aug=.
gen double feb=.
gen double dec=.
local days "27oct2026 11dec2026 15dec2026 26feb2027 30jul2027 02aug2027 13dec2027 15dec2027"
local changes "1850 -3000 (3900+20*plan-5000) (940-75.20*plan) (-x) (1776+74*plan) (-y)"
quietly forvalues j=1/54 {
    replace rate=(lower+upper)/2 if k==5
    replace bal=2500
    forvalues i=1/7 {
        local t1: word `i' of `days'
        local next=`i'+1
        local t2: word `next' of `days'
        local flow: word `i' of `changes'
        replace bal=bal+max(0,bal)*((1+rate)^((td(`t2')-td(`t1'))/365)-1)+`flow'
        if `i'==3 {
            replace feb=bal
        }
        if `i'==5 {
            replace aug=bal
        }
    }
    replace dec=bal
    replace lower=rate if k==5 & min(feb,aug,dec)<0
    replace upper=rate if k==5 & min(feb,aug,dec)>=0
}
foreach balvar in feb aug dec {
    replace `balvar'=0 if abs(`balvar')<1e-8
}
gen double augshort=max(0,-aug)
gen double decshort=max(0,-dec)
gen byte timely=min(feb,aug,dec)>=-1e-8
assert !missing(feb,aug,dec,rate)
assert abs(rate-.0202682733)<1e-9 if plan==1 & pair==1 & k==5
assert !timely if k==2 & pair==1 & plan==1
assert timely if k==3 & pair==1 & plan==1
assert timely if k==1 & pair==4 & plan==0
assert timely if k==5
replace rate=0 if rate<1e-12
keep pair plan k x y rate feb aug dec augshort decshort timely
sort pair plan k
export delimited using results/carry.csv, replace

* Separate fill and availability. 0=before, 1=after on Feb 26; 2..6=Mar 1..5.
clear
set obs 140
gen byte plan=mod(_n-1,2)
gen byte tier=mod(floor((_n-1)/2),2)
gen int filled=1000*mod(floor((_n-1)/4),5)
gen byte when=floor((_n-1)/20)
gen byte lagdays=cond(when<2,0,when+1)
gen double receipt=round(filled*(98+.50*plan)-tier*(min(filled,2000)*.05+max(0,filled-2000)*.15)-2000*(filled>0))
gen double cutoffgap=max(0,365000-(when==0)*receipt)
gen double febgap=max(0,365000-receipt)
gen double jul=receipt-365000+round((50000-plan*filled)*1.88)
gen double aug=jul-115000
gen double end=aug+round((100000-(1-plan)*filled)*1.85)-180000
gen double peak=max(cutoffgap,-aug,-end)/100
gen double exposure=(cutoffgap*lagdays+febgap*(td(30jul2027)-td(26feb2027)-lagdays)+max(0,-jul)*3+max(0,-aug)*(td(13dec2027)-td(02aug2027))+max(0,-end-180000)*2)/100
assert abs(exposure-2021.60)<1e-6 if plan & !tier & when==0 & filled==4000
assert abs(exposure-2553.60)<1e-6 if plan & tier & when==0 & filled==4000
assert peak==3650 if when>0 & filled==4000
assert peak==3860 & end==-381000 if filled==0
assert exposure==10950 if when==2 & !plan & filled==4000
gen double terminal=end/100
gen double cash_in=receipt/100
gen double missed_cutoff=cutoffgap/100
keep plan tier filled when lagdays cash_in missed_cutoff peak exposure terminal
export delimited using results/execution.csv, replace
display "PASS: 40 cash return scenarios + 8 break-even rates, 140 execution paths"

