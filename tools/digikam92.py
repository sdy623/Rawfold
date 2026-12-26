"""Headless Windows x64 test probe, only for the digiKam 9.2 MSVC / Qt 6.11 ABI.
Never load this in the Studio process. No catalog opened, no writeback.
Pass only trusted test files to the same private preview path as digikam86.cpp.
"""
import os,sys,ctypes as c,hashlib
from pathlib import Path
root=Path(os.environ.get('DIGIKAM_PATH',r'C:\Program Files\digiKam'))
os.environ.update(QT_QPA_PLATFORM='offscreen',QT_PLUGIN_PATH=str(root/'plugins'),
                  DK_PLUGIN_PATH=str(root/'plugins'),QT_LOGGING_RULES='*.debug=false')
directory=os.add_dll_directory(str(root))
os.environ['PATH']=str(root)+';'+os.environ['PATH']
ptr=c.c_void_p
integer=c.c_int
def bind(lib,sig,ret,*args):
    fn=getattr(lib,sig)
    fn.argtypes=args
    fn.restype=ret
    return fn
def probe(files,large=5760):
    core,gui,widgets,dk=[c.WinDLL(str(root/(x+'.dll'))) for x in ('Qt6Core','Qt6Gui','Qt6Widgets','digikamcore')]
    version=bind(core,'qVersion',c.c_char_p)()
    if not version.startswith(b'6.11.') or c.sizeof(ptr)!=8:raise RuntimeError('Unsupported Qt ABI')
    argc=integer(1)
    argv=(c.c_char_p*2)(b"cr2c-preview-probe",None)
    def storage():return c.create_string_buffer(4096)
    app=storage()
    bind(widgets,'??0QApplication@@QEAA@AEAHPEAPEADH@Z',ptr,ptr,ptr,ptr,integer)(app,c.byref(argc),argv,0x60b00)
    bind(dk,'?initializeExiv2@MetaEngine@Digikam@@SA_NXZ',c.c_bool)()
    plugins=bind(dk,'?instance@DPluginLoader@Digikam@@SAPEAV12@XZ',ptr)()
    bind(dk,'?init@DPluginLoader@Digikam@@QEAAXXZ',None,ptr)(plugins)
    load=bind(dk,'?loadFastButLargeSynchronously@PreviewLoadThread@Digikam@@SA?AVDImg@2@AEBVQString@@HAEBVIccProfile@2@@Z',ptr,ptr,ptr,integer,ptr)
    icc=storage()
    bind(dk,'??0IccProfile@Digikam@@QEAA@XZ',ptr,ptr)(icc)
    for file in files:
        path=storage()
        bind(core,'??0QString@@QEAA@PEBD@Z',ptr,ptr,c.c_char_p)(path,str(Path(file).resolve()).encode())
        for size in (1280,large):
            img,q,rgb=storage(),storage(),storage()
            load(img,path,size,icc)
            bind(dk,'?copyQImage@DImg@Digikam@@QEBA?AVQImage@@XZ',ptr,ptr,ptr)(img,q)
            bind(gui,'?convertToFormat@QImage@@QEGBA?AV1@W4Format@1@V?$QFlags@W4ImageConversionFlag@Qt@@@@@Z',
                 ptr,ptr,ptr,integer,integer)(q,rgb,13,0) # Format_RGB888
            w,h=[bind(gui,'?'+key+'@QImage@@QEBAHXZ',integer,ptr)(rgb) for key in ('width','height')]
            bits=bind(gui,'?constBits@QImage@@QEBAPEBEXZ',ptr,ptr)(rgb)
            if not (bits and 0<w*h<=64000000):raise ValueError('Empty digiKam preview '+file)
            stride=(w*3+3)&~3
            sha=hashlib.sha256()
            for i in range(h):sha.update(c.string_at(bits+i*stride,w*3))
            print(file,size,w,h,sha.hexdigest(),sep='\t',flush=True)
            for buf in (rgb,q):bind(gui,'??1QImage@@UEAA@XZ',None,ptr)(buf)
            bind(dk,'??1DImg@Digikam@@QEAA@XZ',None,ptr)(img)
        bind(core,'??1QString@@QEAA@XZ',None,ptr)(path)
    bind(dk,'??1IccProfile@Digikam@@QEAA@XZ',None,ptr)(icc)
    bind(widgets,'??1QApplication@@UEAA@XZ',None,ptr)(app)
if __name__=='__main__':
    if sys.argv[1:2]==['--full']:probe(sys.argv[2:],16384)
    else:probe(sys.argv[1:])
