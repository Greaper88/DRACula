# Copyright 2026 DRACula contributors
# SPDX-License-Identifier: Apache-2.0
"""Bounded, device-scoped IPMI adapter. No shell or browser-facing credentials."""
import ipaddress,os,re,shutil,subprocess,time
from .status import FieldRow
from .hardware import SensorHistory, inventory, parse_sdr, parse_sensors

class IpmiError(RuntimeError):pass

# Legacy LAN requires an explicit per-profile opt-in.
TRANSPORTS=(('-I','lanplus','-C','17'),('-I','lanplus','-C','3'),('-I','lan','-A','MD5'))
POLICIES={'strict':TRANSPORTS[:1], 'encrypted':TRANSPORTS[:2], 'legacy':TRANSPORTS}
LABELS=dict(zip(TRANSPORTS,('RMCP+ suite 17','RMCP+ suite 3','LAN MD5 · unencrypted')))
READS={'overview':('mc','info'),'rac':('mc','info'),'power':('chassis','status'),
       'sel':('sel','elist'),'fans':('sdr','type','Fan'),'temperatures':('sdr','type','Temperature'),
       'voltages':('sdr','type','Voltage'),'supplies':('sdr','type','Power Supply'),
       'battery':('sdr','type','Battery'),'intrusion':('sdr','type','Physical Security')}
POWER={'on':'on','off':'off','reset':'reset','cycle':'cycle','soft':'soft'}
INVENTORY={'fru':('fru','print'),'chassis':('chassis','status')}
SDR=('sdr','elist','all')
SENSORS=('sensor','list')
HARDWARE_PAGES={'hardware', *INVENTORY}

class IpmiAdapter:
    name='IPMI'
    def __init__(self,host,user,password,policy='encrypted'):
        self.transports=POLICIES[policy]
        self.host=str(ipaddress.IPv4Address(host));self.user=user;self.password=password
        self.transport=None;self.privilege=None;self.failed_until=0
        self.sensors=SensorHistory()
        self._inventory={}
    @property
    def transport_label(self):
        return LABELS.get(self.transport,'')
    def command(self,command,transport=None,privilege=None):
        if (transport or self.transport) not in self.transports:
            raise IpmiError('Transport is disabled by this device policy.')
        binary=shutil.which('ipmitool')
        if not binary:raise IpmiError('IPMI requires ipmitool on the backend host.')
        env={'PATH':os.defpath,'IPMI_PASSWORD':self.password,'LC_ALL':'C'}
        # -R 1 bounds the command response loop to its initial attempt. Never use
        # -R 0 (interpreted as default retries). No application retry after writes.
        args=[binary,* (transport or self.transport),'-H',self.host,'-U',self.user,'-E','-L',privilege or self.privilege,'-N','2','-R','1',*command]
        return args,env
    def _run(self,command,transport=None,privilege=None):
        args,env=self.command(command,transport,privilege)
        timeout=45 if command in (SDR,SENSORS,INVENTORY['fru']) else 12
        try:r=subprocess.run(args,env=env,capture_output=True,timeout=timeout,check=False)
        except (OSError,subprocess.TimeoutExpired):raise IpmiError('IPMI did not return a definite response.') from None
        if r.returncode:raise IpmiError('IPMI request failed or was not permitted.')
        if len(r.stdout)>2_000_000:raise IpmiError('IPMI response was too large.')
        return r.stdout.decode('utf-8','replace').strip()
    def sol_access(self):
        """Find enabled SOL over an authenticated, encrypted IPMI 2.0 transport."""
        if not shutil.which('ipmitool'):
            return None
        transports = [transport for transport in self.transports if transport[1] == 'lanplus']
        if self.transport in transports:
            transports.remove(self.transport)
            transports.insert(0, self.transport)
        privilege = self.privilege or 'ADMINISTRATOR'
        for transport in transports:
            try:
                output = self._run(('sol', 'info'), transport, privilege)
            except IpmiError:
                continue
            if re.search(r'^Enabled[ \t]*:[ \t]*true[ \t]*$', output, re.MULTILINE | re.IGNORECASE):
                return transport, privilege
            return None
        return None
    def probe(self):
        if self.transport:return self.state()
        if time.monotonic()<self.failed_until:raise IpmiError('IPMI is unavailable; retry after a minute.')
        if not shutil.which('ipmitool'):raise IpmiError('IPMI requires ipmitool on the backend host.')
        for privilege in ('ADMINISTRATOR','USER'):
            for transport in self.transports:
                try:
                    state=self._parse_state(self._run(('chassis','power','status'),transport,privilege))
                    self.transport=transport;self.privilege=privilege;return state
                except IpmiError:pass
        self.failed_until=time.monotonic()+60
        raise IpmiError('IPMI login/status unavailable with the saved credentials.')
    @staticmethod
    def _parse_state(output):
        match=re.fullmatch(r'Chassis Power is (on|off)',output,re.I)
        if not match:raise IpmiError('IPMI power state was not recognized.')
        return match[1].upper()
    def state(self):
        if not self.transport:return self.probe()
        return self._parse_state(self._run(('chassis','power','status')))
    def power_status(self):return self.probe(),self.privilege=='ADMINISTRATOR'
    def submit_power(self,action):
        if action not in POWER or not self.transport or self.privilege!='ADMINISTRATOR':raise IpmiError('IPMI power control is not available.')
        self._run(('chassis','power',POWER[action]))
    def _optional(self,command):
        try:return self._run(command)
        except IpmiError:return ''

    def discover_hardware(self):
        """Probe once per connection. Defer long sensor reads on standard BMCs."""
        if not self.transport:
            try:self.probe()
            except IpmiError:return set()
        pages=set()
        info=self._optional(('sdr','info'))
        count=re.search(r'^\s*Record Count\s*:\s*(\d+)',info,re.I|re.M)
        has_sensors = count and count[1].strip('0')
        if not count:
            # Some BMCs can read sensors but lack repository statistics.
            has_sensors = parse_sdr(self._optional(SDR)) or parse_sensors(self._optional(SENSORS))
        if has_sensors:
            pages.add('hardware')
        for key,command in INVENTORY.items():
            rows=inventory(self._optional(command),fru=key=='fru')
            if rows:
                pages.add(key)
                if key=='fru':self._inventory[key]=rows
        return pages

    def _sensor_page(self):
        samples=parse_sdr(self._optional(SDR))
        errors=[]
        if not samples:
            samples=parse_sensors(self._optional(SENSORS))
            if not samples:
                self.sensors=SensorHistory()
                return [],['No IPMI sensor readings returned.']
            self.sensors.set_limits(samples,samples)
            errors.append('Decoded sensor states are unavailable. Showing the sensor list.')
        elif self.sensors.signature(samples)!=self.sensors.roster:
            # Never reuse readings. Only limits are stable for the same SDR roster.
            details=parse_sensors(self._optional(SENSORS))
            self.sensors.set_limits(samples,details)
            if not details:
                self.sensors.roster=None
                errors.append('Sensor thresholds are unavailable.')
        return self.sensors.rows(samples),errors

    def page(self,key):
        if key not in READS and key not in HARDWARE_PAGES:return [],['This page is not available through IPMI.']
        if not self.transport:self.probe()
        if key=='hardware':return self._sensor_page()
        if key in INVENTORY:
            rows=self._inventory.pop(key,None)
            if rows is None:rows=inventory(self._run(INVENTORY[key]),fru=key=='fru')
            return rows,[] if rows else ['No IPMI records returned.']
        output=self._run(READS[key]);rows=[]
        for index,line in enumerate(output.splitlines()):
            if not line.strip() or re.search(r'not found|no (matching |sensor |SDR )?records|not supported',line,re.I):continue
            if '|' in line:
                fields=[p.strip() for p in line.split('|')];name=fields[0];value=' · '.join(fields[1:])
            elif ':' in line:name,value=(p.strip() for p in line.split(':',1))
            else:name,value='Record '+str(index+1),line.strip()
            # Status rows only; credentials/session material never leave adapter.
            if re.search(r'password|secret|token|session.?id|community|auth.*key',name,re.I):continue
            rows.append(FieldRow('IPMI',name,value,changeability='read-only',evidence='Reported by BMC via IPMI'))
        return rows,[]
    def close(self):
        self.password='';self.transport=None;self.privilege=None
        self._inventory.clear();self.sensors=SensorHistory()
