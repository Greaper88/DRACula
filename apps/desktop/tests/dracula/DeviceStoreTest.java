// Copyright 2026 DRACula contributors
// SPDX-License-Identifier: Apache-2.0
package dracula;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

public final class DeviceStoreTest {
 public static void main(String[] args)throws Exception {
  Path root=Files.createTempDirectory("dracula-vault-test-");
  try {
   String host="192.0.2.10", password="synthetic-device-secret";
   try(DeviceStore store=new DeviceStore(root)){
    if(!store.profiles.isEmpty())throw new AssertionError("Fresh install seeded devices");
    store.unlock("synthetic-master".toCharArray());
    store.identities.put(host,new DeviceStore.Identity("a".repeat(64),"SYN123","2026-11-01T12:00:00Z"));
    store.put(null,new DeviceStore.Profile("Lab",host,"operator",true),password.toCharArray());
   }
   String profile=Files.readString(root.resolve("devices.properties"));
   if(profile.contains(password)||profile.contains("synthetic-master"))throw new AssertionError("Plaintext profile contains secret");
   byte[] original=Files.readAllBytes(root.resolve("passwords.vault"));
   if(new String(original,StandardCharsets.ISO_8859_1).contains(password))throw new AssertionError("Vault contains plaintext password");
   try(DeviceStore store=new DeviceStore(root)){
    if(store.password(host).length!=0)throw new AssertionError("Password available before unlock");
    try{store.unlock("wrong".toCharArray());throw new AssertionError("Wrong master accepted");}catch(javax.crypto.AEADBadTagException expected){}
    if(!Arrays.equals(original,Files.readAllBytes(root.resolve("passwords.vault"))))throw new AssertionError("Failed unlock modified vault");
    store.unlock("synthetic-master".toCharArray());
    if(!password.equals(new String(store.password(host))))throw new AssertionError("Password did not round-trip");
    if(!store.profiles.get(host).user().equals("operator"))throw new AssertionError("Username lost");
    if(!store.identities.get(host).tag().equals("SYN123"))throw new AssertionError("Identity lost after restart");
    var account=new DeviceStore.Profile("Lab",host,"changed",true);
    try{store.put(host,account,store.password(host));throw new AssertionError("Saved password followed account");}
    catch(IllegalArgumentException expected){}
    var moved=new DeviceStore.Profile("Moved","192.0.2.11","newuser",true,"strict",true);
    try{store.put(host,moved,store.password(host));throw new AssertionError("Saved password followed target");}
    catch(IllegalArgumentException expected){}
    store.put(host,moved,"reentered".toCharArray(),true);
    if(store.password(host).length!=0||!store.identities.isEmpty())throw new AssertionError("Old host credential or trust retained");
   }
   try(DeviceStore store=new DeviceStore(root)){
    store.unlock("synthetic-master".toCharArray());
    if(!"reentered".equals(new String(store.password("192.0.2.11"))))throw new AssertionError("New credential lost");
    var restored=store.profiles.get("192.0.2.11");
    if(!restored.ipmiOnly()||!"strict".equals(restored.policy()))throw new AssertionError("IPMI settings lost");
    store.remove("192.0.2.11");
   }
   Files.writeString(root.resolve("machines.txt"),"192.0.2.99\n");
   try(DeviceStore store=new DeviceStore(root)){
    if(!store.profiles.isEmpty())throw new AssertionError("Removing the last device resurrected default or legacy profiles");
   }
   byte[] tampered=Files.readAllBytes(root.resolve("passwords.vault"));tampered[tampered.length-1]^=1;Files.write(root.resolve("passwords.vault"),tampered);
   try(DeviceStore store=new DeviceStore(root)){
    try{store.unlock("synthetic-master".toCharArray());throw new AssertionError("Tampered vault accepted");}catch(javax.crypto.AEADBadTagException expected){}
   }
   javax.swing.SwingUtilities.invokeAndWait(()->{
    var hostField=new javax.swing.JTextField(host);
    var userField=new javax.swing.JTextField("operator");
    var field=new javax.swing.JPasswordField(password);
    Manager.clearOnChange(field,hostField,userField);
    userField.setText("changed");
    if(field.getDocument().getLength()!=0)throw new AssertionError("Username edit retained secret");
    field.setText(password);hostField.setText("192.0.2.12");
    if(field.getDocument().getLength()!=0)throw new AssertionError("Address edit retained secret");
   });
   System.out.println("PASS: encrypted credential persistence, wrong-password handling, host changes, removal, and tamper detection");
  }finally{try(var paths=Files.walk(root)){for(Path path:paths.sorted(Comparator.reverseOrder()).toList())Files.deleteIfExists(path);}}
 }
}
