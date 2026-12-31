"""Safe TLS diagnostic and early isolated child setup, no market network."""
import os, ssl, unittest
from unittest.mock import patch,Mock
from investpilot.data.providers import ak_tls_setup,ak_network_detail,ak_call,AKFailure

class TLSTests(unittest.TestCase):
    def test_wrapped_certificate(self):
        root=ssl.SSLCertVerificationError(1,'CERTIFICATE_VERIFY_FAILED: unable to get local issuer certificate secret')
        outer=RuntimeError('private proxy URL',root)
        msg=ak_network_detail(outer)
        self.assertIn('证书验证失败',msg)
        self.assertNotIn('secret',msg)
        self.assertNotIn('private',msg)
    def test_hostname_expiry_and_eof(self):
        for reason,expected in [('CERTIFICATE_VERIFY_FAILED: hostname mismatch','主机名'),('CERTIFICATE_VERIFY_FAILED: certificate expired','过期'),('UNEXPECTED_EOF_WHILE_READING','提前断开'),('WRONG_VERSION_NUMBER','协议版本异常')]:
            self.assertIn(expected,ak_network_detail(ssl.SSLError(1,reason)))
    def test_proxy_and_rate_limit(self):
        for kind,expected in [('ProxyError','代理连接失败'),('Push2RateLimitError','限流')]:
            e=type(kind,(Exception,),{})('private credentials')
            self.assertIn(expected,ak_network_detail(e))
            self.assertNotIn('private',ak_network_detail(e))
    def test_verification_error_not_retried(self):
        a=Mock();a.stock_zh_a_hist_em.side_effect=ssl.SSLError(1,'CERTIFICATE_VERIFY_FAILED')
        with self.assertRaises(AKFailure) as caught:ak_call(a,'stock_zh_a_hist_em')
        self.assertIn('未替换最近有效值',str(caught.exception))
        self.assertIn('证书验证失败',str(caught.exception))
        a.stock_zh_a_hist_em.assert_called_once()
    def test_windows_uses_system_trust_and_explicit_ca_preserved(self):
        mock=Mock()
        with patch('investpilot.data.providers.sys.platform','win32'),patch.dict(os.environ,{},clear=True),patch.dict('sys.modules',{'truststore':mock}):
            ak_tls_setup();mock.inject_into_ssl.assert_called_once()
            with patch.dict(os.environ,{'REQUESTS_CA_BUNDLE':'managed-ca.pem'}):
                ak_tls_setup();mock.inject_into_ssl.assert_called_once()
        with patch('investpilot.data.providers.sys.platform','linux'),patch.dict('sys.modules',{'truststore':mock}):
            ak_tls_setup();mock.inject_into_ssl.assert_called_once()
    def test_missing_optional_truststore(self):
        with patch('investpilot.data.providers.sys.platform','win32'),patch.dict(os.environ,{},clear=True),patch.dict('sys.modules',{'truststore':None}):
            ak_tls_setup()
if __name__=='__main__':unittest.main()
