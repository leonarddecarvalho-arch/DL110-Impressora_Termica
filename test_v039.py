"""Pure computational regression tests. No printer, BLE scanner or real connection."""
import asyncio
import math
import tempfile
import threading
import types
import unittest
from pathlib import Path

from PIL import Image
import GF_MAC_Label_Studio_v039 as app
import GF_MAC_Transport_v039 as tr


def sample():
    im=Image.new("RGB",(320,96),"white")
    for x in range(50,110):
        for y in range(30,45):
            im.putpixel((x,y),(0,0,0))
    return im


class FakeScanner:
    @staticmethod
    async def discover(timeout=7):
        return [
            types.SimpleNamespace(name="D110_DEMO",address="MOCK_A"),
            types.SimpleNamespace(name="Other",address="MOCK_X"),
            types.SimpleNamespace(name="D110_DEMO",address="MOCK_A"),
            types.SimpleNamespace(name="d110_test",address="MOCK_B"),
            types.SimpleNamespace(name=None,address="MOCK_C"),
        ]


class FakeBleClient:
    def __init__(self):
        self.services=self
        self.writes=[]
        self.notifications={}
    def get_characteristic(self,ident):
        return types.SimpleNamespace(uuid=ident,properties=["notify","write-without-response"],max_write_without_response_size=20)
    async def start_notify(self,ident,callback):
        self.notifications[ident]=callback
    async def write_gatt_char(self,ch,raw,response=False):
        self.writes.append(bytes(raw))
        reply={
            bytes.fromhex("10ff20f0"):b"D110",
            bytes.fromhex("10ff20f1"):b"V1.0.4",
            bytes.fromhex("10ff40"):b"\x00",
        }.get(bytes(raw))
        if reply is not None:
            self.notifications[tr.RX](self.get_characteristic(tr.RX),reply)


class Tests(unittest.TestCase):
    def test_raster_shape_polarity(self):
        packet=tr.render(sample())
        self.assertEqual(len(packet),3848)
        self.assertEqual(packet[:8],tr.HEADER)
        self.assertEqual(tr.preview(packet).size,(320,96))
        self.assertEqual(tr.preview(packet).getpixel((50,30)),0)
        self.assertEqual(tr.preview(packet).getpixel((0,0)),255)

    def test_calibration_one_pixel_and_bounds(self):
        pkt=tr.render(sample())
        pitch=25.4/203
        shifted=tr.shift(pkt,pitch,0)
        self.assertEqual(tr.preview(shifted).getpixel((50,30)),255)
        self.assertEqual(tr.preview(shifted).getpixel((51,30)),0)
        down=tr.shift(pkt,0,pitch)
        self.assertEqual(tr.preview(down).getpixel((50,30)),255)
        self.assertEqual(tr.preview(down).getpixel((50,31)),0)
        self.assertEqual(tr.shift(pkt,0.05,0),pkt)
        with self.assertRaises(ValueError):
            tr.shift(pkt,0,-5)

    def test_settings_persist(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            self.assertEqual(app.load_settings(home),app.DEFAULT)
            app.save_settings({"x":-0.375,"y":0.25},home)
            self.assertEqual(app.load_settings(home),{"x":-0.375,"y":0.25})

    def test_generic_demo_and_editor(self):
        for k in ("Capacitor","Eletrolítico","Resistor","Fusível","LED","CI","Diversos"):
            image=app.editor_image(k,"47 µF","25 V")
            self.assertEqual(len(tr.render(image)),3848)
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            app.ensure_demo_catalog(home)
            self.assertEqual(len(list(home.glob("*.png"))),3)
            app.ensure_demo_catalog(home)
            self.assertEqual(len(list(home.glob("*.png"))),3)

    def test_job_quantity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"a.png"
            sample().save(path)
            self.assertEqual(len(app.jobs([(path,2)],app.DEFAULT)),2)
            with self.assertRaises(ValueError):
                app.jobs([(path,21)],app.DEFAULT)

    def test_battery_standard(self):
        for n in (0,38,100):
            self.assertEqual(tr.standard_battery_display(bytes([n])),str(n)+"% (serviço padrão BLE)")
        for raw in (b"",bytes([101]),bytes([0,38]),None):
            self.assertEqual(tr.standard_battery_display(raw),"indisponível")
        self.assertIn("38% (D110)",tr.battery_display(bytes([0,38])))

    def test_ble_scan_filter_no_writes(self):
        devices=asyncio.run(tr.discover_d110(scanner=FakeScanner))
        self.assertEqual(devices,[("D110_DEMO","MOCK_A"),("d110_test","MOCK_B")])

    def test_unchanged_packets_and_pacing(self):
        packet=tr.shift(tr.render(sample()),.5,.1)
        client=FakeBleClient()
        sleeps=[]
        async def sleeper(seconds):
            sleeps.append(seconds)
        asyncio.run(tr.transmit(client,packet,lambda *args:None,sleeper))
        self.assertEqual(len(tr.sequence(packet)),7)
        self.assertEqual(b"".join(client.writes[3:]),b"".join(tr.sequence(packet)))
        self.assertEqual(sleeps.count(.002),math.ceil(len(packet)/20))
        self.assertTrue(all(len(w)<=20 for w in client.writes))
        self.assertEqual(client.writes.count(bytes.fromhex("1d0c")),1)

    def test_batch_success_failure_reject_and_stop(self):
        packet=tr.render(sample())
        for mode, expected in [("ok","finished"),("failure","uncertain_failure"),("reject","stopped"),("stop","stopped")]:
            seen=[]
            log=[]
            stop=threading.Event()
            async def send(data):
                seen.append(data)
                if mode=="failure":raise RuntimeError("simulated")
            async def approve(name,idx,total):
                if mode=="stop":stop.set()
                return mode!="reject"
            asyncio.run(app.run_batch([("example",packet)]*3,send,stop,log.append,approve))
            self.assertEqual(log[-1]["state"],expected)
            self.assertEqual(len(seen),3 if mode=="ok" else 1)
            self.assertTrue(all(row.get("state")!="retry" for row in log))




class BatteryQueryTest(unittest.TestCase):
    def test_proprietary_raw_only(self):
        class Client(FakeBleClient):
            async def write_gatt_char(self,ch,raw,response=False):
                self.writes.append(bytes(raw))
                self.notifications[tr.RX](types.SimpleNamespace(uuid=tr.RX),bytes([0,38]))
            async def stop_notify(self,ident):
                self.notifications.pop(ident)
        c=Client()
        result=asyncio.run(tr.proprietary_battery(c))
        self.assertEqual(c.writes,[bytes.fromhex("10ff50f1")])
        self.assertIn("38% (D110)",result)
        self.assertIn("88% (D110)",tr.battery_display(bytes([0,88])))
        for raw in (b"",bytes([1,88]),bytes([0,101]),bytes([88])):
            self.assertIn("resposta",tr.battery_display(raw))
        self.assertFalse(c.notifications)

    def test_battery_boundaries(self):
        for n in (0,38,88,100):
            self.assertIn(str(n)+"% (D110)",tr.battery_display(bytes([0,n])))
            self.assertIn(str(n)+"% (D110)",tr.battery_display(bytes([2,n])))
        self.assertIn("externa provável",tr.battery_display(bytes([2,99])))
        self.assertIn("bateria provável",tr.battery_display(bytes([0,88])))
        self.assertIn("01 58",tr.battery_display(bytes([1,88])))
        self.assertIn("00 65",tr.battery_display(bytes([0,101])))

if __name__=="__main__":
    unittest.main(verbosity=2)

