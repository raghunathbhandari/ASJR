import unittest
from workspace_health import health_row

class Tests(unittest.TestCase):
    def test_idle(self):
        self.assertEqual(health_row([dict(clients=0,status='DEGRADED')],100)['status'],'SKIP')
    def test_ready(self):
        self.assertEqual(health_row([dict(clients=1,last_success=99,status='READY')],100)['status'],'PASS')
    def test_sampling_failure(self):
        self.assertEqual(health_row([dict(clients=1,last_success=99,sampling_error='RuntimeError')],100)['status'],'FAIL')
    def test_expired_snapshot(self):
        self.assertEqual(health_row([dict(clients=1,last_success=10,status='READY')],100)['status'],'FAIL')
    def test_upstream(self):
        self.assertEqual(health_row([dict(clients=1,last_success=99,status='DEGRADED')],100)['status'],'WARN')
    def test_demo(self):
        self.assertEqual(health_row([dict(clients=1,last_success=99,status='DEMO')],100)['status'],'SKIP')
    def test_sanitized(self):
        r=health_row([dict(clients=1,last_success=99,sampling_error='DU123456 private token')],100)
        self.assertNotIn('DU123456',str(r))
        self.assertNotIn('token',str(r))

if __name__=='__main__':unittest.main()
