"""Offline checks for the desktop and skill's shared report projection."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'skills/rawfold-report/scripts'))
import rawfold_feedback as report


def fixture():
    def row(ext,raw,xmp,arc,codec):
        return dict(file='PRIVATE-79.'+ext,relative='C:/PRIVATE-79',result='PRIVATE-79',
                    verified=True,proof=dict(source_B=raw,restored_B=raw,xmp_B=xmp,
                    archive_B=arc,source_sha256='9'*64,restored_sha256='9'*64,
                    archive_sha256='8'*64,cmp='PASS',filesystem=dict(checked='PASS',
                    filename='PRIVATE-79',codec=codec,created=9781234567890)))
    return dict(version=3,app_version='0.1.0',build=15,mode='pack-refine',
                files=[row('CR2',3000,0,2400,'CR2'),row('CR3',900,100,1100,'RAW · Deflate'),
                dict(verified=False,result='PRIVATE-79',file='PRIVATE-79.ARW',proof=None)],
                recycle={'paths':['PRIVATE-79']})


class Feedback(unittest.TestCase):
    def test_weighted_xmp_and_threshold(self):
        data=fixture()
        original=copy.deepcopy(data)
        identity,preset,n,total,groups=report.summarize(data)
        self.assertEqual((identity,preset,n,total.count),('0.1.0 · Build 15','High',3,2))
        self.assertEqual((total.savings,total.growth,total.below),('12.50%',1,2))
        self.assertEqual(groups['CR3','RAW · Deflate'].savings,'-10.00%')
        self.assertIn('Generic wrapping',report.render(data))
        self.assertEqual(original,data)

    def test_no_free_text(self):
        data=fixture()
        data.update(mode='PRIVATE-79',app_version='PRIVATE-79',build='PRIVATE-79')
        row=data['files'][0]
        row['file']='PRIVATE-79.PRIVATE-79'
        row['proof']['filesystem']['codec']='PRIVATE-79'
        output=report.render(data)
        for token in ('PRIVATE-79','9781234567890','9'*64,'8'*64):
            self.assertNotIn(token,output)
        self.assertIn('not recorded',output)

    def test_fail_closed(self):
        data=fixture()
        data['files'][0]['proof']['restored_sha256']='0'*64
        data['files'][1]['proof']['source_B']=True
        text=report.render(data)
        self.assertIn('Matched: 0',text)
        self.assertIn('Savings: N/A',text)
        with self.assertRaises(ValueError):
            report.render(dict(version=33,files=[]))

    def test_cli_does_not_replace(self):
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/'receipt.json'
            dest=Path(d)/'out.md'
            src.write_text(json.dumps(fixture()),encoding='utf8')
            cmd=[sys.executable,'-B','-X','utf8',report.__file__,src,'--out',dest]
            self.assertEqual(subprocess.run(cmd,capture_output=True).returncode,0)
            self.assertEqual(dest.read_text(encoding='utf8'),report.render(fixture()))
            dest.write_text('retain',encoding='utf8')
            self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
            self.assertEqual(dest.read_bytes(),b'retain')
            src.write_text('not JSON',encoding='utf8')
            self.assertNotEqual(subprocess.run(cmd[:6],capture_output=True).returncode,0)


if __name__=='__main__':
    unittest.main()
