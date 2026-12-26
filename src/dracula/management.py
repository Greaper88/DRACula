# Copyright 2026 DRACula contributors
# SPDX-License-Identifier: Apache-2.0
"""Shared management session: protocol adapters expose only their capabilities.

DRAC 5 HTTP handles vendor settings/KVM metadata; IPMI independently authenticates
and supplies standard BMC status/power. Future Redfish adapters belong here, not
in either UI. A failed write is never routed to a second adapter.
"""
from .configuration import ConfigEditor
from .ipmi import IpmiAdapter,LABELS,HARDWARE_PAGES,READS,IpmiError
from .identity import IdentityError
from .power import Drac5Power,PowerController
from .status import BY_KEY,fetch_page,FieldRow
from .sol import available as sol_available

class ManagementSession:
    def __init__(self,device,user,password,policy="encrypted",ipmi_only=False,allow_fallback=True):
        self.device=device;self.ipmi=IpmiAdapter(device.host,user,password,policy);self.http_ready=False;self.source='Unavailable';self.closed=False
        try:
            if not ipmi_only:
                try:
                    device.login(user,password)
                    self.http_ready=True
                    self.source='DRAC HTTP'
                except IdentityError:raise
                except Exception:
                    if not allow_fallback:raise
        except Exception:
            device.close();self.ipmi.close();raise
        if not self.http_ready:
            try:self.ipmi.probe();self.source='IPMI'
            except Exception:
                device.close();self.ipmi.close();raise RuntimeError('Neither DRAC HTTP nor IPMI could authenticate with the saved credentials.') from None
        self.editor=ConfigEditor(device)
        self.power=PowerController(device.host,Drac5Power(device) if self.http_ready else None,self.ipmi)
        self.power_model=None;self._ipmi_pages=None
        self.ipmi_only=ipmi_only
        self._hardware_pages=None
        self._sol_access=None
        self._sol_checked=False
    def sol_access(self):
        if not self._sol_checked:
            self._sol_access=self.ipmi.sol_access() if sol_available() else None
            self._sol_checked=True
        return self._sol_access
    def capabilities(self):
        sol=bool(self.sol_access())
        if self._hardware_pages is None:
            self._hardware_pages=self.ipmi.discover_hardware()
        transport={'ipmi_transport':self.ipmi.transport_label,
                   'sol_transport':LABELS.get(self._sol_access[0],'') if sol else ''}
        if self.http_ready:
            pages=[key for key in BY_KEY if key not in HARDWARE_PAGES or key in self._hardware_pages]
            return {**transport,'pages':pages,'kvm':True,'settings':True,'source':'DRAC HTTP','sol':sol}
        if self._ipmi_pages is None:
            self._ipmi_pages=['power',*sorted(self._hardware_pages)]
            for key in READS:
                if key=='power':continue
                if READS[key][0]=='sdr' and 'hardware' not in self._hardware_pages:continue
                try:
                    rows,errors=self.ipmi.page(key)
                    if rows and not errors:self._ipmi_pages.append(key)
                except Exception:pass
        return {**transport,'pages':self._ipmi_pages,'kvm':False,'settings':False,'source':'IPMI','sol':sol,
                'power_control':self.ipmi.privilege=='ADMINISTRATOR'}
    def page(self,key):
        self.power_model=None
        if key in HARDWARE_PAGES:
            self.source='IPMI'
            try:return self.ipmi.page(key)
            except IpmiError:return [],['IPMI hardware information is unavailable.']
        if key=='power':
            self.power_model=self.power.status();p=self.power_model;self.source=p['source']
            if self.source=='IPMI':self.http_ready=False
            return [FieldRow('Power','Power state',p['state'],changeability='read-only'),FieldRow('Connection','Source',p['source'],changeability='read-only')],([] if p['state']!='UNKNOWN' else ['Power status is unavailable.'])
        if self.http_ready:
            page=BY_KEY[key]
            try:
                if any(a.startswith('Apply ') or a=='Edit user' for a in page.actions):
                    rows=self.editor.read(key);errors=[]
                else:rows,errors=fetch_page(self.device,page,detailed=True)
                if not errors:self.source='DRAC HTTP';return rows,errors
                if rows:self.source='DRAC HTTP';return rows,errors
            except IdentityError:raise
            except Exception:pass
            self.http_ready=False
        try:
            rows,errors=self.ipmi.page(key);self.source='IPMI'
            if self.ipmi_only:return rows,errors
            return rows,['DRAC HTTP unavailable; showing supported IPMI status only.',*errors]
        except Exception:return [],['This page is unavailable through DRAC HTTP and IPMI.']
    def close(self):
        if self.closed:return
        self.closed=True;self.power.close();self.editor.close();self.device.close();self.ipmi.close()
