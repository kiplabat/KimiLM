"""Fixed control volume rate audit. Run python3 audit.py [file.json] or pipe JSON.
{"inlets":[[1,500,5]],"outlets":[[1,400,5.1]],"heat":[],"work":100}
Ports [kg/s, h J/kg, s J/(kg K), optional speed m/s, optional elevation m].
Heat entries [W into volume, boundary K]. Work W out excludes flow work.
Optional storage [kg/s, W, W/K] and optional T0 K. Use common reference states.
Residual signs are input minus output minus accumulation. No automatic pass threshold.
"""
import sys, json, math

def check(data):
    required = {'inlets','outlets','heat','work'}
    if not isinstance(data,dict) or not required <= data.keys() or data.keys()-required-{'storage','T0'}:
        raise ValueError(__doc__)
    def number(x):
        if type(x) not in (int,float) or not math.isfinite(x):
            raise ValueError('Expected finite number')
        return x
    def vector(row, lengths):
        if not isinstance(row,list) or len(row) not in lengths:
            raise ValueError(__doc__)
        return list(map(number,row))
    dm,de,ds = vector(data.get('storage',[0,0,0]),[3])
    m,e,s = [-dm],[-de,-number(data['work'])],[-ds]
    for key in ('inlets','outlets','heat'):
        if not isinstance(data[key],list):
            raise ValueError(__doc__)
    for key,sign in [('inlets',1),('outlets',-1)]:
        for row in data[key]:
            flow,h,entropy,c,z = (vector(row,[3,4,5])+[0,0])[:5]
            if flow<0 or c<0:
                raise ValueError('Use nonnegative mass rates and speeds')
            m.append(sign*flow)
            e.append(sign*flow*(h+c*c/2+9.80665*z))
            s.append(sign*flow*entropy)
    for row in data['heat']:
        q,t=vector(row,[2])
        if t<=0:
            raise ValueError('Boundary K must be positive')
        e.append(q)
        s.append(q/t)
    gen=-math.fsum(s)
    out=dict(mass_residual_kg_s=math.fsum(m),energy_residual_W=math.fsum(e),
             inferred_Sgen_W_K=gen)
    if 'T0' in data:
        if number(data['T0'])<=0:
            raise ValueError('T0 must be positive')
        out['inferred_destruction_W']=gen*data['T0']
    return {k:number(v) for k,v in out.items()}

def test():
    base=dict(inlets=[],outlets=[],heat=[[600,600],[-300,300]],work=300,T0=300)
    assert all(x==0 for x in check(base).values())
    assert check(dict(base,heat=[[600,600],[-200,300]],work=400))['inferred_Sgen_W_K']<0
    assert check(dict(base,heat=[[600,600],[-600,300]],work=0))['inferred_destruction_W']==300
    assert all(v==0 for v in check(dict(base,heat=[],work=0,inlets=[[2,100,1,10]],storage=[2,300,2])).values())
    for bad in [dict(heat=[[1,0]]),dict(work=float('nan')),dict(inlets=[[-1,2,3]])]:
        try:
            check(dict(base,**bad))
        except ValueError:
            continue
        raise AssertionError(bad)
    print('7 checks passed')

if __name__=='__main__':
    if sys.argv[1:]==['--test']:
        test()
    else:
        try:
            with open(sys.argv[1],encoding='utf-8') if len(sys.argv)>1 else sys.stdin as source:
                print(json.dumps(check(json.load(source)),indent=2))
        except (OSError,ValueError,OverflowError) as error:
            print(error,file=sys.stderr)
            sys.exit(2)
