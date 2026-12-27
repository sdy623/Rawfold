"""Deterministic README figures. Values come from the audited CSVs, not estimated rates."""
from html import escape
import argparse
from paired import root,need,load

WHITE='#f4f6fa';GRAY='#acb6c4';AMBER='#ffb567';MINT='#80debe'
class Chart:
    def __init__(self,title,height):
        self.lines=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {height}" width="1200" height="{height}" role="img">',
                    f'<title>{escape(title)}</title>',
                    '<g font-family="Segoe UI">']
        self.rect(0,0,1200,height,'#171a1e',18)
        self.text(38,48,title,27,WHITE,600)
        self.text(1160,47,'Rawfold',23,AMBER,600,'end')
    def rect(self,x,y,w,h,c,r=0):
        self.lines.append(f'<rect x="{x}" y="{y}" width="{w:.2f}" height="{h}" rx="{r}" fill="{c}"/>')
    def text(self,x,y,name,size=18,c=WHITE,weight=400,align='start'):
        self.lines.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{c}" font-weight="{weight}" text-anchor="{align}">{escape(str(name))}</text>')
    def bar(self,x,y,span,val,scale,c):
        need(0<=val<=scale,(val,scale))
        self.rect(x,y-8,span,12,'#30363d',4)
        actual=span*val/scale
        self.rect(x,y-8,actual,12,c,min(4,actual/2))
        self.text(x+span+92,y+5,f'{val:.2f}%',18,c,600,'end')
    def svg(self):return '\n'.join(self.lines+['</g>','</svg>',''])

def overview(zh):
    main=[r for r in load('benchmarks/08/regression/runs.csv') if r['set']=='5d3' and r['mode']=='archive' and r['round']=='1']
    more=[r for r in load('benchmarks/08/runs.csv') if r['mode']=='refine' and r['round']=='1']
    need(len({r['source_sha256'] for r in main+more})==len(main+more)==47,'distinct 47')
    comp=[r for r in more if r['coding']=='compressed']
    rows=[('Canon 5D Mark III  ·  CR2',main)]
    for b,fmt in [('Sony','ARW'),('Nikon','NEF'),('Fujifilm','RAF')]:
        rows.append((b+'  ·  '+fmt,[r for r in comp if r['brand']==b]))
    rows.extend([('机内压缩小计' if zh else 'Camera-compressed',main+comp),
                 ('未压缩原片' if zh else 'Uncompressed',[r for r in more if r['coding']=='uncompressed']),
                 ('全部样本' if zh else 'Combined',main+more)])
    c=Chart('原 47 张样本 · 完整归档节省比例' if zh else 'Space saved by group  /  original 47 files',450)
    c.text(38,92,'原片类型' if zh else 'INPUT',15,GRAY)
    c.text(324,92,'张数' if zh else 'FILES',15,GRAY,400,'end')
    for n in range(0,61,10):c.text(375+n*11.5,92,f'{n}%',15,GRAY,400,'middle')
    for i,(label,group) in enumerate(rows):
        a=sum(int(r['orig_B']) for r in group);b=sum(int(r['archive_B']) for r in group)
        y=130+43*i+15*(i>=4)+12*(i==6)
        if i in (4,6):c.rect(38,y-30,1120,1,'#363b44')
        c.text(38,y+5,label,19,WHITE,600 if i in (4,6) else 400)
        c.text(324,y+5,len(group),19,GRAY,400,'end')
        c.bar(375,y,690,100*(1-b/a),60,AMBER if i<=3 else MINT)
    return c.svg()

def canon(zh):
    data=load('benchmarks/10/summary.csv')
    singles=[r for r in data if r['series'] not in ('DSLR','EOS R series') and r['mode']=='refine' and r['input']!='all']
    rows={(r['series'],r['input']):r for r in singles}
    need(len(rows)==len(singles)==34,'one point per capture')
    def saved(row):
        return 100*(1-int(row['archive_B'])/int(row['source_B']))
    total,=[r for r in data if (r['series'],r['format'],r['input'],r['mode'])==('DSLR','CR2','all','refine')]
    cameras=list(dict.fromkeys(r['camera'] for r in load('benchmarks/10/inputs.csv')))
    cr2=[n for n in cameras if rows[n,'RAW']['format']=='CR2']
    cr3=[n for n in cameras if rows[n,'RAW']['format']=='CR3']
    need(len(cr2)==7 and len(cr3)==15,'camera groups')
    title='佳能各机型 · 完整归档节省比例' if zh else 'Canon  /  space saved per camera'
    c=Chart(title,750)
    c.text(38,83,'每个机型、每种模式各 1 张，两个面板使用不同刻度。' if zh else
           'One file per camera and capture mode. The two panels use different scales.',17,GRAY)
    c.rect(466,115,1,575,'#393d43')
    c.text(38,132,'CR2   /   0 – 25%',20,AMBER,600)
    c.text(495,132,'CR3   /   0 – 3%',20,MINT,600)
    c.text(815,132,'RAW',17,GRAY,600,'middle')
    c.text(1050,132,'C-RAW',17,GRAY,600,'middle')
    for i,name in enumerate(cr2):
        y=179+i*66
        c.text(38,y,name,18)
        c.bar(38,y+24,295,saved(rows[name,'RAW']),25,AMBER)
    c.text(38,666,'其他 CR2 合计' if zh else 'Other CR2s combined',18,WHITE,600)
    c.text(425,666,f"{saved(total):.2f}%",20,AMBER,600,'end')
    for i,name in enumerate(cr3):
        y=170+i*36+(8 if name=='EOS 90D' else 0)
        if name=='EOS 90D':c.rect(495,y-22,663,1,'#40464b')
        c.text(495,y+5,name,18)
        for j,q in enumerate(('RAW','CRAW')):
            x=704+j*237;row=rows.get((name,q))
            if row and row['accepted']=='1':
                c.bar(x,y,125,saved(row),3,MINT if not j else '#8cc6ff')
            else:
                c.text(x+107,y+5,('无预览' if zh else 'No JPEG') if row else '—',16,GRAY,400,'middle')
    c.text(38,724,'无预览 = 没有可用机内 JPEG，未归档。  — = 本组无该模式样本。' if zh else
           'No JPEG = no suitable camera JPEG; file rejected.     — = no sample for this mode.',16,GRAY)
    return c.svg()

def cr3(zh):
    data=[r for r in load('benchmarks/cr3-jpeg/phase/runs.csv')
          if r['variant']=='candidate' and r['round']=='1']
    rows={(r['camera'],r['quality']):r for r in data}
    cameras=list(dict.fromkeys(r['camera'] for r in data))
    need(len(rows)==len(data)==27 and len(cameras)==15 and all(
        r['status']==r['cmp']==r['times']=='PASS' for r in data),'CR3 coverage')
    c=Chart('佳能 CR3  /  按机型与记录模式节省的空间' if zh else
            'Canon CR3  /  space saved by camera and recording mode',790)
    c.text(38,84,'Build 18   ·   高压缩   ·   每格一张原片，含全尺寸预览和还原数据' if zh else
           'Build 18   ·   Maximum   ·   One file per bar, including the full preview and recovery data',18,GRAY)
    c.text(38,133,'相机' if zh else 'CAMERA',16,GRAY,600)
    c.text(248,133,'RAW',19,AMBER,600)
    c.text(728,133,'C-RAW',19,MINT,600)
    for x in (248,728):
        for v in (0,5,10,15,20):
            c.text(x+v*17,162,f'{v}%',15,GRAY,400,'middle')
    for i,name in enumerate(cameras):
        y=196+i*37+8*(name=='EOS 90D')
        if name=='EOS 90D':c.rect(38,y-26,1120,1,'#40464b')
        c.text(38,y+5,name,18)
        for x,q,color in ((248,'RAW',AMBER),(728,'CRAW',MINT)):
            r=rows.get((name,q))
            if r:
                c.bar(x,y,340,100*(1-int(r['archive_B'])/int(r['orig_B'])),20,color)
            else:c.text(x,y+5,'—',18,GRAY)
    c.text(38,765,'—  清单无该模式样本。R5 Mark II 和 R8 的四张 HDR 原片均已计入。' if zh else
           '—  No sample for this mode. All four HDR files from the R5 Mark II and R8 are included.',17,GRAY)
    return c.svg()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--write',action='store_true',help='Regenerate the project-owned figures')
    args=p.parse_args()
    for name,draw in [('savings-10',overview),('canon-10',canon),('cr3-18',cr3)]:
        for cn in (False,True):
            path=root/'docs'/(name+('-zh' if cn else '')+'.svg')
            body=draw(cn)
            if args.write:path.write_text(body,encoding='utf-8',newline='\n')
            need(path.read_text(encoding='utf-8')==body,path)
            print('PASS',path.name)
