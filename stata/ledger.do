version 18
* Prices per 100 face. The ledger below uses integer cents.
foreach file in payments fees boundary {
    import delimited "inputs/`file'.csv", clear varnames(1) asdouble
    if "`file'"=="fees" {
        assert _N==36
        isid x fee
        gen y=1800
    }
    else {
        gen fee=20
    }
    if "`file'"=="boundary" {
        assert _N==176
        isid tier plan x y
    }
    else {
        gen tier=0
        if "`file'"=="payments" {
            assert _N==104
            isid x y
        }
    }
    assert !missing(x,y,fee,tier)
    foreach p in a b {
        local isb=("`p'"=="b")
        gen double net`p'=round((40*(98+.5*`isb'-.10*tier)-fee)*100)
        gen double feb`p'=250000+100000*1.85-300000+net`p'-500000
        assert feb`p'>=0
        gen double aug`p'=feb`p'+round((50000-4000*`isb')*1.88)-round(x*100)
        gen double dec`p'=aug`p'+round((96000+4000*`isb')*1.85)-round(y*100)
        gen double gap`p'=max(0,-aug`p',-dec`p')/100
        gen byte first`p'=cond(aug`p'<0,8,cond(dec`p'<0,12,0))
        if "`file'"!="boundary" {
            assert abs(gap`p'-ref`p')<1e-7
            if "`file'"=="payments" {
                assert first`p'==d`p'
            }
        }
        else {
            assert abs(gap`p'-refgap)<1e-7 & first`p'==datecode if plan==`isb'
        }
        foreach z in net feb aug dec {
            replace `z'`p'=`z'`p'/100
        }
    }
    display "PASS `file' rows = " _N
    export delimited using results/`file'.csv, replace
}
* Two-tier fill, fixed fee per security sold. Balance after all bills may be negative.
import delimited "inputs/lots.csv", clear varnames(1) asdouble
assert _N==140
isid sc q1 q2
assert q1+q2==total & q2<=cond(sc==2,2000,4000) & q1<=4000
assert mod(q1,1000)==0 & mod(q2,1000)==0 & min(q1,q2)>=0
gen double fee=20*((q1>0)+(q2>0))
gen double net=round((min(q1,2000)*98.45+max(q1-2000,0)*98.35+min(q2,2000)*97.95+max(q2-2000,0)*97.85)/100-fee,.01)
gen double feb=round((net-3650)*100)
gen double cutoff=cond(sc==4,-365000,feb)
gen double aug=feb+round((50000-q1)*1.88)-cond(sc==3,110000,115000)
gen double dec=aug+round((100000-q2)*1.85)-cond(sc==3,187000,180000)
gen double gap=max(0,-cutoff,-aug,-dec)/100
gen first=cond(cutoff<0,2,cond(aug<0,8,cond(dec<0,12,0)))
gen double mark=cond(sc==5,.01,cond(sc==6,.03,.02))
gen double nav=round(dec/100+(50000-q1)*1.0188/(1+mark)^((td(31jul2028)-td(15dec2027))/365)+(100000-q2)*1.0185/(1+mark)^((td(11dec2028)-td(15dec2027))/365),.01)
assert abs(net-refnet)<1e-7 & fee==reffee & first==datecode
assert abs(gap-refgap)<1e-7 & (gap==0)==timely
assert abs(nav-refnav)<1e-7
gsort sc -timely total -nav fee q1 q2
by sc: gen byte selected=timely & _n==1
assert best==selected
list sc q1 q2 gap nav if selected, noobs
assert gap==3650 if sc==4 & q1==0 & q2==4000
assert abs(gap-9.60)<1e-7 if sc==2 & q1==2000 & q2==2000
keep sc q1 q2 total fee net gap first nav selected
export delimited using results/lots.csv, replace
display "PASS: 140 sale combinations, including end assets and selection"

