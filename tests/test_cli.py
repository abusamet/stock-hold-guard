import io, json, sys, unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from stock_hold_guard.cli import main
ARGS=["--products",str(ROOT/"examples/products.csv"),"--holds",str(ROOT/"examples/holds.csv"),
      "--now","2026-12-20T05:00:00+06:00"]
class T(unittest.TestCase):
    def run_cli(self,extra):
        buf=io.StringIO()
        with redirect_stdout(buf): code=main(ARGS+extra)
        return code,buf.getvalue()
    def test_text_report(self):
        code,out=self.run_cli([]); self.assertEqual(code,0); self.assertIn("oversold",out)
    def test_json_report(self):
        code,out=self.run_cli(["--json"]); data=json.loads(out)
        self.assertEqual(data["summary"]["oversold_skus"],1)
        self.assertEqual(data["summary"]["expired_holds"],1)
    def test_strict_exit_2(self):
        code,_=self.run_cli(["--strict"]); self.assertEqual(code,2)
    def test_missing_file_exit_1(self):
        buf=io.StringIO()
        with redirect_stderr(buf):
            code=main(["--products","nope.csv","--holds","nope.csv"])
        self.assertEqual(code,1)
if __name__=="__main__": unittest.main()
