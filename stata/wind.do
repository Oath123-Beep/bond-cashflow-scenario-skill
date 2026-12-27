version 18
* Run from the stata directory. Pass a local workbook path as the first argument.
args book
if c(changed) {
    display as error "Use a new session."
    exit 4
}
if "`book'"=="" {
    display as error "Expected a local .xlsx file argument"
    exit 198
}
confirm file "`book'"
tempfile both
foreach code in 243450 244356 {
    import excel "`book'", sheet("`code'") cellrange(A3:G6) allstring clear
    assert strpos(B[1],"`code'")>0
    assert B[2]==cond("`code'"=="243450","GK25DDH1","GK25DDH2")
    assert strpos(E[3],"全价")>0 & strpos(F[3],"单位]元")>0 & strpos(G[3],"单位]元")>0
    assert E[4]=="originclose_b" & F[4]=="volume_b" & G[4]=="amount_b"
    import excel "`book'", sheet("`code'") cellrange(A7:G240) clear
    isid A, sort
    assert A[1]==td(05jan2026) & A[195]==td(27oct2026) & A[233]==td(18dec2026) & A[234]==td(21dec2026)
    assert !missing(E,F,G) & F>=0 & G>=0 & ((F>0)==(G>0)) if _n<=233
    assert missing(F) & missing(G) if _n==234
    assert abs(E[195]-cond("`code'"=="243450",101.0816,102.0020))<1e-7 & F[195]==0 & G[195]==0
    gen long code=`code'
    gen byte phase=cond(_n<=195,1,cond(_n<=233,2,3))
    gen byte pos=F>0 & G>0 if !missing(F,G)
    gen byte zero=F==0 & G==0 if !missing(F,G)
    gen byte zero5=zero*zero[_n-1]*zero[_n-2]*zero[_n-3]*zero[_n-4] if inrange(_n,5,195)
    gen int zrun=cond(zero==1,1,0)
    replace zrun=zrun[_n-1]+1 if _n>1 & zero==1 & phase==phase[_n-1]
    gen byte nodata=missing(G,F)
    gen byte win=!missing(zero5)
    gen byte observed=!missing(pos)
    if "`code'" == "243450" {
        save "`both'"
    }
    else {
        append using "`both'"
    }
}
bysort A: assert _N==2 & code[1]!=code[2]
collapse (sum) observed pos zero win zero5 nodata (max) zrun, by(code phase)
assert observed==195 & win==191 & pos==cond(code==243450,8,6) & zero5==cond(code==243450,159,166) if phase==1
assert observed==38 & pos==1 if phase==2
assert observed==0 & nodata==1 if phase==3
export delimited using wind_summary.csv, replace
display "WIND_OK"

