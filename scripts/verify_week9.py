"""Verify the public sample without reading any licensed data."""
import json, sys
from decimal import Decimal as D
from week9 import EX, check, read, run

def verify():
    check(__debug__, '请关闭 Python 优化选项再运行历史校验')
    import QuantLib as q
    check(q.__version__=='1.44','需 QuantLib 1.44')
    r=run()
    check(r==read(EX/'results/week9-dates.json'),'逐日结果发生变化')
    rows=read(EX/'results/week9-gk25ddh2-quantlib.json')['samples']
    check(len(rows)==6 and rows[0]['settlement']==r['dates'][1]['date'],'旧组数')
    cases=rows+[dict(metrics=r['dates'][i]['model']) for i in (0,2)]
    for case in cases:
        m=case['metrics']
        check(len(m)==5,'指标数')
        for v in m.values():
            check(D(v['abs_diff'])<=D(v['tolerance']),'差异超过上限')
        for side in ('decimal','quantlib'):
            check(abs(D(m['dirty'][side])-D(m['clean'][side])-D(m['accrued'][side]))<D('2e-10'),'净全价')
    check([x['discriminates'] for x in r['dates']]==[True,False,True],'日期识别')
    # Perturb one new Friday only. The ordinary-day cross-check must catch this.
    import week9
    from unittest.mock import patch
    baseline=week9.verify
    def shifted(fx):
        data=baseline(fx)
        if len(fx['samples'])>6:
            data['samples'][0]['metrics']['accrued']['decimal']='1.60'
        return data
    with patch.object(week9,'verify',shifted):
        try:
            run()
        except ValueError as exc:
            check(str(exc)=='独立应计复核','非预期异常')
        else:
            raise ValueError('错误应计未被拦截')
    return dict(distinct_cases=len(cases),metric_pairs=5*len(cases),dates=3,distinguishing_days=2)
if __name__=='__main__':
    print(json.dumps(verify(),ensure_ascii=False))
