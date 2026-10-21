import copy
import unittest
from unittest.mock import patch
import companion_recover_specialists as recovery


class CandidateRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.image={'image_id':'sha256:verified'}
        self.env={'DATABASE_URL':'isolated','AI_AGENT_PROVIDER_EXECUTION_ENABLED':'true'}
        self.old={'Config':{'User':'akworld'},'Mounts':[
            {'Type':'volume','Name':'brain','Source':'/vol/brain','Destination':'/var/lib/ak-companion-brain','RW':True},
            {'Type':'bind','Source':'/root/hmac','Destination':'/run/secrets/ak_fcm_relay_hmac','RW':False}]}
        self.value={'Image':'sha256:verified','State':{'Running':False,'Status':'exited'},
            'Config':{'User':'akworld','Env':['PATH=/bin']+[k+'='+v for k,v in self.env.items()],
                'Labels':{'ak.source':recovery.SOURCE,'ak.scope':'executive-companion-scoped-delivery'},
                'Cmd':['uvicorn','app.main:app','--host','0.0.0.0','--port','8000','--workers','1','--access-log']},
            'HostConfig':{'ReadonlyRootfs':True,'Privileged':False,'CapAdd':None,'CapDrop':['ALL'],
                'SecurityOpt':['no-new-privileges:true'],'Memory':768*1024**2,'NanoCpus':1000000000,
                'PidsLimit':160,'RestartPolicy':{'Name':'unless-stopped'},
                'PortBindings':{'8000/tcp':[{'HostIp':'127.0.0.1','HostPort':'18086'}]},
                'Tmpfs':{'/tmp':'rw,nosuid,size=128m,mode=1777'}},
            'NetworkSettings':{'Networks':{recovery.NETWORK:{},recovery.FRONT:{}}},
            'Mounts':copy.deepcopy(self.old['Mounts'])}
    def validate(self):
        with patch.object(recovery.guard,'inspect',return_value={'Config':{'Env':['PATH=/bin']}}):
            recovery.validate_candidate(self.value,self.image,self.env,self.old)
    def test_stopped_verified_candidate_accepted(self):self.validate()
    def test_live_candidate_or_changed_image_rejected(self):
        self.value['State']['Running']=True
        with self.assertRaises(ValueError):self.validate()
        self.value['State']['Running']=False;self.value['Image']='wrong'
        with self.assertRaises(ValueError):self.validate()
    def test_unexpected_or_missing_environment_rejected(self):
        self.value['Config']['Env'].append('UNREVIEWED_PROVIDER_KEY=changed')
        with self.assertRaises(ValueError):self.validate()
    def test_public_port_and_security_relaxations_rejected(self):
        for field,value in [('ReadonlyRootfs',False),('Privileged',True),('CapAdd',['NET_ADMIN']),('Memory',0),('PidsLimit',0),('Tmpfs',{})]:
            old=self.value['HostConfig'][field];self.value['HostConfig'][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):self.validate()
            self.value['HostConfig'][field]=old
        self.value['HostConfig']['PortBindings']['8000/tcp'][0]['HostIp']='0.0.0.0'
        with self.assertRaises(ValueError):self.validate()
    def test_storage_and_network_change_rejected(self):
        self.value['Mounts'][1]['RW']=True
        with self.assertRaises(ValueError):self.validate()
        self.value['Mounts']=copy.deepcopy(self.old['Mounts'])
        self.value['NetworkSettings']['Networks']['original-backend']={}
        with self.assertRaises(ValueError):self.validate()
    def test_embedded_route_probe_compiles(self):compile(recovery.ROUTE_PROBE,'route_probe','exec')

if __name__=='__main__':unittest.main()
