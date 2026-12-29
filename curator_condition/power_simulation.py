# Each pair has its own label distribution q_i; curators draw independently from it.
# Hard pairs reproduce round 2's 56% pairwise agreement; easy-pair agreement is assumed.
import numpy as np
rng=np.random.default_rng(42);HARD=294/1124
def alpha_for(agree,base):
    # Dirichlet(c*base): E[sum q^2]=(1+c*sum b^2)/(1+c)
    s=(base**2).sum(); c=(1-agree)/(agree-s); return c*base
def draw(q): return (rng.random(q.shape[:-1])[...,None]>q.cumsum(-1)).sum(-1).clip(max=2)
def study(n,reps,easy,agent):
    hard=rng.random((reps,n))<HARD
    q=np.where(hard[...,None],rng.dirichlet(alpha_for(166/294,np.array([.41,.28,.31])),(reps,n)),
               rng.dirichlet(alpha_for(easy,np.array([.6,.38,.02])),(reps,n)))
    h=np.stack([draw(q) for _ in range(3)],-1); a=draw(q)
    if agent=='modal': a=np.where(rng.random(a.shape)<.5,q.argmax(-1),a)
    if agent=='worse5': a=np.where(rng.random(a.shape)<WORSE[easy],(a+1)%3,a)
    A=(a[...,None]==h).mean(-1); H=((h[...,0]==h[...,1])*1.+(h[...,0]==h[...,2])+(h[...,1]==h[...,2]))/3
    d=A-H; m=d.mean(1); se=d.std(1,ddof=1)/np.sqrt(n); return m,se,H.mean()
WORSE={}
for easy in (.8,.9,.95):
    WORSE[easy]=.07
    m1=study(1000,200,easy,'worse5')[0].mean(); WORSE[easy]*=.05/-m1
print('easy  agent   n   curator_agree true_diff halfwidth  P(pass -5) P(pass -10)')
for easy in (.8,.9,.95):
    for ag in ('equal','modal','worse5'):
        for n in (168,300,500,1000):
            m,se,H=study(n,2000,easy,ag); lo=m-1.96*se
            print(f'{easy:.2f} {ag:7}{n:5} {H:.3f} {m.mean():+.3f} {1.96*se.mean():.3f} {(lo>-.05).mean():.2f} {(lo>-.10).mean():.2f}')
