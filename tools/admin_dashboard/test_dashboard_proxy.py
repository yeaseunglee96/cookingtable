"""실제 Nginx에서 Basic 보호·서버 헤더 교체·URI/JSON 전달을 검증한다.
합성 upstream만 사용한다. docker images: nginx:stable-alpine, eclipse-temurin:17-jdk.
생성한 두 컨테이너만 제거하며 운영 자원이나 DB에 접근하지 않는다.
"""
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
import urllib.request
import urllib.error
import uuid

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
KEY = 'fixture_dashboard_key_012345678901234567890123456789'
ORIGIN = 'https://dashboard.example.test'
JAVA = r'''
import com.sun.net.httpserver.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
public class Upstream {
 static String q(String s) { return s==null ? "null" : "\""+s.replace("\\","\\\\").replace("\"","\\\"").replace("\n","\\n").replace("\r","\\r")+"\""; }
 public static void main(String[] a) throws Exception {
  var s=HttpServer.create(new InetSocketAddress("127.0.0.1",8010),0);
  s.createContext("/",x->{
   var h=x.getRequestHeaders();
   boolean valid=System.getenv("FIXTURE_KEY").equals(h.getFirst("X-Robotable-Dashboard-Key"));
   String json="{\"key_ok\":"+valid+",\"path\":"+q(x.getRequestURI().getPath())+",\"actor\":"+q(h.getFirst("X-Robotable-Dashboard-Actor"))+",\"authorization_present\":"+(h.getFirst("Authorization")!=null)+",\"cookie_present\":"+(h.getFirst("Cookie")!=null)+",\"origin\":"+q(h.getFirst("Origin"))+",\"method\":"+q(x.getRequestMethod())+",\"body\":"+q(new String(x.getRequestBody().readAllBytes(),StandardCharsets.UTF_8))+"}";
   byte[] b=json.getBytes(StandardCharsets.UTF_8);h=x.getResponseHeaders();h.set("Content-Type","application/json");h.set("Cache-Control","no-store");h.set("Set-Cookie","fixture_should_not_reach_browser=1");
   x.sendResponseHeaders(valid?200:403,b.length);x.getResponseBody().write(b);x.close();
  });s.start();
 }
}
'''

def docker(*args):
    return subprocess.check_output(['docker', *args], stderr=subprocess.STDOUT, text=True).strip()


class DashboardProxyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='robotable-787-proxy-')
        cls.folder = Path(cls.temp.name).resolve()
        assert cls.folder.parent == Path(tempfile.gettempdir()).resolve()
        cls.containers = []
        suffix = uuid.uuid4().hex[:10]
        try:
            (cls.folder/'Upstream.java').write_text(JAVA, encoding='utf-8')
            encoded = base64.b64encode(hashlib.sha1(b'fixture-password').digest()).decode()
            (cls.folder/'auth').write_text('operator:{SHA}'+encoded+'\n', encoding='ascii')
            (cls.folder/'key.conf').write_text(f'proxy_set_header X-Robotable-Dashboard-Key "{KEY}";\n', encoding='ascii')
            snippet=(REPO/'infra/network/server/nginx/snippets/k15e109-dashboard-participation.conf').read_text(encoding='utf-8')
            snippet=snippet.replace('/etc/nginx/k15e109-admin.htpasswd','/fixture/auth').replace('/etc/nginx/snippets/robotable-dashboard-participation-key.conf','/fixture/key.conf')
            (cls.folder/'routes.conf').write_text(snippet,encoding='utf-8')
            (cls.folder/'nginx.conf').write_text('events {}\nhttp { access_log off; limit_req_zone $binary_remote_addr zone=k15e109_admin:1m rate=1000r/s; server { listen 8080; include /fixture/routes.conf; } }\n',encoding='ascii')
            upstream='robotable-787-upstream-'+suffix
            docker('run','-d','--pull=never','--name',upstream,'-p','127.0.0.1::8080','-e','FIXTURE_KEY='+KEY,'-v',str(cls.folder)+':/fixture:ro','eclipse-temurin:17-jdk','java','--source','17','/fixture/Upstream.java')
            cls.containers.append(upstream)
            nginx='robotable-787-nginx-'+suffix
            docker('run','--rm','--pull=never','--network','container:'+upstream,'-v',str(cls.folder)+':/fixture:ro','nginx:stable-alpine','nginx','-t','-c','/fixture/nginx.conf')
            docker('run','-d','--pull=never','--name',nginx,'--network','container:'+upstream,'-v',str(cls.folder)+':/fixture:ro','nginx:stable-alpine','nginx','-c','/fixture/nginx.conf','-g','daemon off;')
            cls.containers.append(nginx)
            port=docker('port',upstream,'8080/tcp').split(':')[-1]
            cls.base='http://127.0.0.1:'+port
            for _ in range(40):
                try:
                    if cls.call(auth=True)[0]==200: break
                except (OSError,urllib.error.URLError): pass
                time.sleep(.25)
            else: raise RuntimeError('격리 프록시가 준비되지 않았습니다.')
        except Exception:
            cls.tearDownClass(); raise

    @classmethod
    def tearDownClass(cls):
        for name in reversed(cls.containers):
            subprocess.run(['docker','rm','-f',name],capture_output=True,check=False)
        cls.temp.cleanup()

    @classmethod
    def call(cls,path='/admin/api/participation',method='GET',auth=False,headers=None,body=None):
        h=dict(headers or {})
        if auth: h['Authorization']='Basic '+base64.b64encode(b'operator:fixture-password').decode()
        r=urllib.request.Request(cls.base+path,method=method,headers=h,data=body)
        try:
            with urllib.request.urlopen(r,timeout=5) as response: return response.status,{k.lower():v for k,v in response.headers.items()},response.read()
        except urllib.error.HTTPError as e: return e.code,{k.lower():v for k,v in e.headers.items()},e.read()

    def test_basic_auth_is_required_on_every_api_location(self):
        self.assertEqual(401,self.call()[0])
        self.assertEqual(401,self.call(headers={'Authorization':'Basic Zm9yZ2VkOmZvcmdlZA=='})[0])
        p='/admin/api/participation/selections/'+str(uuid.uuid4())
        self.assertEqual(401,self.call(p,method='POST',headers={'Origin':ORIGIN,'Content-Type':'application/json'},body=b'{}')[0])

    def test_browser_credentials_and_forged_internal_headers_do_not_reach_upstream(self):
        status,headers,body=self.call(auth=True,headers={'Cookie':'fixture-browser-cookie=1','X-Robotable-Dashboard-Key':'forged','X-Robotable-Dashboard-Actor':'attacker'})
        data=json.loads(body)
        self.assertEqual(200,status);self.assertTrue(data['key_ok']);self.assertEqual('operator',data['actor'])
        self.assertFalse(data['authorization_present']);self.assertFalse(data['cookie_present'])
        self.assertNotIn('set-cookie',headers);self.assertEqual('no-store',headers['cache-control'])
        self.assertEqual('/internal/dashboard/v1/participation',data['path'])

    def test_selection_and_cancellation_keep_json_origin_and_exact_id(self):
        uid=str(uuid.uuid4());payload=b'{"reason":"fixture-reason"}'
        for method in ['POST','DELETE']:
            with self.subTest(method=method):
                status,_,body=self.call('/admin/api/participation/selections/'+uid,method,True,{'Origin':ORIGIN,'Content-Type':'application/json'},payload)
                data=json.loads(body);self.assertEqual(200,status);self.assertEqual(method,data['method'])
                self.assertEqual('/internal/dashboard/v1/participation/selections/'+uid,data['path'])
                self.assertEqual(payload.decode(),data['body']);self.assertEqual(ORIGIN,data['origin'])

    def test_other_paths_and_methods_are_not_a_general_admin_proxy(self):
        for p in ['/internal/dashboard/v1/participation','/admin/api/anything','/admin/api/participation/selections/not-a-uuid']:
            with self.subTest(path=p): self.assertEqual(404,self.call(p,auth=True)[0])
        self.assertEqual(403,self.call(method='POST',auth=True,body=b'{}')[0])
        self.assertEqual(403,self.call('/admin/api/participation/selections/'+str(uuid.uuid4()),auth=True)[0])

if __name__=='__main__': unittest.main()
