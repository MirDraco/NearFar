#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <initguid.h>
#include <devpkey.h>
#include <devguid.h>
#include <setupapi.h>
#include <cfgmgr32.h>
#include <shlobj.h>
#include <knownfolders.h>
#include <sddl.h>
#include <wintrust.h>
#include <array>
#include <filesystem>
#include <stdexcept>
#include <algorithm>
#include "policy.h"

namespace fs=std::filesystem;
using policy::State;
static void require(bool ok){if(!ok)throw std::runtime_error("Cannot verify installation condition");}
struct Handle {HANDLE h=INVALID_HANDLE_VALUE; ~Handle(){if(h&&h!=INVALID_HANDLE_VALUE)CloseHandle(h);} };
struct Devs {HDEVINFO h; ~Devs(){if(h!=INVALID_HANDLE_VALUE)SetupDiDestroyDeviceInfoList(h);} };
static fs::path known(REFKNOWNFOLDERID id){ PWSTR p=nullptr; require(SUCCEEDED(SHGetKnownFolderPath(id,KF_FLAG_DONT_VERIFY,nullptr,&p))); fs::path r(p);CoTaskMemFree(p);return r; }
static fs::path app(){return known(FOLDERID_ProgramFilesX64)/L"NearFar";}
static fs::path assets(){return app()/L"SetupSupport";}
static bool signer(const fs::path& path){SP_INF_SIGNER_INFO_W si{};si.cbSize=sizeof(si);const bool ok=SetupVerifyInfFileW(path.c_str(),nullptr,&si)!=FALSE;DWORD code=GetLastError();
    return policy::officialSigner(ok,code,si.DigitalSigner);}
static std::vector<BYTE> prop(HDEVINFO set,SP_DEVINFO_DATA& dn,const DEVPROPKEY& k,DEVPROPTYPE want){
    DEVPROPTYPE t=0;DWORD n=0;auto a=SetupDiGetDevicePropertyW(set,&dn,&k,&t,nullptr,0,&n,0);auto err=GetLastError();
    if(!a&&err==ERROR_NOT_FOUND)return {};require(!a&&err==ERROR_INSUFFICIENT_BUFFER&&n&&n<=1024*1024);
    std::vector<BYTE> buf(n);
    require(SetupDiGetDevicePropertyW(set,&dn,&k,&t,buf.data(),n,&n,0)&&t==want&&n>0&&n<=buf.size());
    buf.resize(n);return buf;
}
static std::wstring wide(const std::vector<BYTE>& b){
    require(b.size()%sizeof(wchar_t)==0);
    std::wstring t(b.size()/sizeof(wchar_t),L'\0');if(!b.empty())memcpy(t.data(),b.data(),b.size());return t;
}
static std::wstring text(const std::vector<BYTE>& b){
    if(b.empty())return {};auto t=wide(b);require(t.back()==0);t.pop_back();require(t.find(L'\0')==t.npos);return t;
}
static unsigned long number(const std::vector<BYTE>& b){if(b.empty())return ~0ul;DWORD n;require(b.size()==sizeof(n));memcpy(&n,b.data(),sizeof(n));return n;}
static std::vector<std::wstring> multisz(const std::vector<BYTE>& b){
    if(b.empty())return {};
    const auto list=wide(b);
    if(list.size()==1 && list[0]==0)return {}; // Empty DEVPROP STRING_LIST.
    require(list.size()>=2 && list.back()==0);
    std::vector<std::wstring> ids;
    for(size_t pos=0;pos<list.size()-1;){
        const auto end=list.find(L'\0',pos);require(end>pos && end<list.size()-1);
        ids.emplace_back(list.substr(pos,end-pos));pos=end+1;
    }
    return ids;
}
static std::wstring instanceId(HDEVINFO set,SP_DEVINFO_DATA& dev){
    wchar_t id[MAX_DEVICE_ID_LEN]{};DWORD n=0;
    require(SetupDiGetDeviceInstanceIdW(set,&dev,id,MAX_DEVICE_ID_LEN,&n) && n>1 && n<=MAX_DEVICE_ID_LEN && id[n-1]==0);
    std::wstring result(id,n-1);require(result.find(L'\0')==result.npos);return result;
}
static bool publishedName(const std::wstring& inf){
    return inf.size()>=8 && inf.size()<=20 && !_wcsnicmp(inf.c_str(),L"oem",3) &&
           policy::eq(inf.substr(inf.size()-4),L".inf") && inf.find_first_not_of(L"0123456789",3)==inf.size()-4;
}
static policy::Node address(HDEVINFO set,SP_DEVINFO_DATA& dev){
    policy::Node n;n.instance=instanceId(set,dev);
    n.ids=multisz(prop(set,dev,DEVPKEY_Device_HardwareIds,DEVPROP_TYPE_STRING_LIST));
    n.compatibleIds=multisz(prop(set,dev,DEVPKEY_Device_CompatibleIds,DEVPROP_TYPE_STRING_LIST));return n;
}
static policy::SetupClass setupClass(HDEVINFO set,SP_DEVINFO_DATA& dev){
    const auto guid=prop(set,dev,DEVPKEY_Device_ClassGuid,DEVPROP_TYPE_GUID);
    GUID value{};if(!guid.empty()){require(guid.size()==sizeof(value));memcpy(&value,guid.data(),sizeof(value));}
    static constexpr GUID nullClass{};
    const auto name=prop(set,dev,DEVPKEY_Device_Class,DEVPROP_TYPE_STRING);
    if(IsEqualGUID(value,GUID_DEVCLASS_DISPLAY) && IsEqualGUID(dev.ClassGuid,GUID_DEVCLASS_DISPLAY) &&
       (name.empty() || policy::eq(text(name),L"Display")))return policy::SetupClass::display;
    // Allow only absent/zero class or Windows' defined Unknown setup class,
    // and no recorded class name. An arbitrary class or disagreement blocks.
    const bool absentClass=IsEqualGUID(value,nullClass) && (IsEqualGUID(dev.ClassGuid,nullClass) || IsEqualGUID(dev.ClassGuid,GUID_DEVCLASS_UNKNOWN));
    const bool unknownClass=IsEqualGUID(value,GUID_DEVCLASS_UNKNOWN) && IsEqualGUID(dev.ClassGuid,GUID_DEVCLASS_UNKNOWN);
    return name.empty() && (absentClass || unknownClass) ? policy::SetupClass::unclassified : policy::SetupClass::other;
}
static policy::Evidence missingSoftwareKey(HDEVINFO set,SP_DEVINFO_DATA& dev){
    const auto key=SetupDiOpenDevRegKey(set,&dev,DICS_FLAG_GLOBAL,0,DIREG_DRV,KEY_READ);
    if(key!=INVALID_HANDLE_VALUE){RegCloseKey(key);return policy::Evidence::present;}
    const auto error=GetLastError();
    return error==ERROR_KEY_DOES_NOT_EXIST || error==ERROR_FILE_NOT_FOUND ? policy::Evidence::missing : policy::Evidence::unknown;
}
static void evidence(HDEVINFO set,SP_DEVINFO_DATA& dev,policy::Node& n){
    const auto present=prop(set,dev,DEVPKEY_Device_IsPresent,DEVPROP_TYPE_BOOLEAN);
    n.present=present.size()==1 && present[0]==static_cast<BYTE>(DEVPROP_TRUE);
    n.problem=number(prop(set,dev,DEVPKEY_Device_ProblemCode,DEVPROP_TYPE_UINT32));
    n.status=number(prop(set,dev,DEVPKEY_Device_DevNodeStatus,DEVPROP_TYPE_UINT32));
    n.setupClass=setupClass(set,dev);
    n.rootEnumerator=policy::eq(text(prop(set,dev,DEVPKEY_Device_EnumeratorName,DEVPROP_TYPE_STRING)),L"ROOT");
    const auto inf=prop(set,dev,DEVPKEY_Device_DriverInfPath,DEVPROP_TYPE_STRING);
    const auto provider=prop(set,dev,DEVPKEY_Device_DriverProvider,DEVPROP_TYPE_STRING);
    const auto version=prop(set,dev,DEVPKEY_Device_DriverVersion,DEVPROP_TYPE_STRING);
    const auto driver=prop(set,dev,DEVPKEY_Device_Driver,DEVPROP_TYPE_STRING);
    const auto service=prop(set,dev,DEVPKEY_Device_Service,DEVPROP_TYPE_STRING);
    const auto presence=[](const std::vector<BYTE>& value){return value.empty() ? policy::Evidence::missing : policy::Evidence::present;};
    n.binding={driver.empty() ? missingSoftwareKey(set,dev) : policy::Evidence::present,
               presence(inf),presence(provider),presence(version),presence(service)};
    n.identity=policy::officialDriver(text(provider),text(version)) && n.problem!=~0ul && n.status!=~0ul;
    const auto name=text(inf);
    if(n.setupClass==policy::SetupClass::display && n.identity && publishedName(name)){
        const auto path=known(FOLDERID_Windows)/L"INF"/name;n.signedInf=signer(path);
    }
}
struct Scan { std::vector<policy::Node> nodes; };
static Scan enumerate(){
    // Include disconnected nodes so the log can mention leftovers.
    Devs ds{SetupDiGetClassDevsW(nullptr,nullptr,nullptr,DIGCF_ALLCLASSES)};require(ds.h!=INVALID_HANDLE_VALUE);
    Scan scan;
    for(DWORD i=0;;++i){
        SP_DEVINFO_DATA dev{};dev.cbSize=sizeof(dev);
        if(!SetupDiEnumDeviceInfo(ds.h,i,&dev)){require(GetLastError()==ERROR_NO_MORE_ITEMS);break;}
        auto n=address(ds.h,dev);if(!policy::candidate(n))continue;
        evidence(ds.h,dev,n);scan.nodes.push_back(std::move(n));
    }
    return scan;
}
static State probe(Scan* observed=nullptr){
    auto scan=enumerate();
    const auto result=policy::inspect(scan.nodes);
    if(result.state==policy::blocked){
        fwprintf(stderr,L"MttVDD device check blocked: candidates=%zu; reason=%ls.\n",
                 result.candidates,policy::issueName(result.issue));
        if(result.problem!=~0ul)fwprintf(stderr,L"MttVDD device problem code: %lu.\n",result.problem);
    }
    if(observed)*observed=std::move(scan);
    return result.state;
}
static State reportProbe(){try{
    const auto state=probe();
    const wchar_t* reason=L"unverified";
    switch(state){
        case policy::ready: reason=L"existing official VDD ready";break;
        case policy::absent: reason=L"no connected MttVDD device";break;
        case policy::unbound: reason=L"one MttVDD device without a driver";break;
        case policy::blocked: reason=L"existing VDD candidate failed identity, uniqueness, presence or health checks";break;
        case policy::restart: reason=L"existing VDD reports restart required";break;
        default: break;
    }
    fwprintf(stderr,L"Driver probe: %ls (code %d).\n",reason,state);
    return state;
}catch(...){
    fwprintf(stderr,L"Driver probe: could not complete verification (code %d).\n",policy::failed);
    return policy::failed;
}}
static bool elevated(){HANDLE raw=nullptr;require(OpenProcessToken(GetCurrentProcess(),TOKEN_QUERY,&raw)!=0);Handle h{raw};TOKEN_ELEVATION el{};DWORD n=0;require(GetTokenInformation(h.h,TokenElevation,&el,sizeof(el),&n)!=0);return el.TokenIsElevated!=0;}
int wmain(int argc,wchar_t** argv){try{
    if(argc!=2)return policy::failed;
    const std::wstring arg=argv[1];
    if(arg==L"user-token")return elevated()?policy::tokenUnsafe:policy::ready;
    // Inno installs this binary only to its fixed protected directory. Refuse alternate invocation.
    wchar_t module[32768]{};auto len=GetModuleFileNameW(nullptr,module,32768);require(len&&len<32767);
    if(!policy::eq(module,(assets()/L"NearFarInstall.exe").c_str()))return policy::untrusted;
    SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32);
    if(arg==L"probe")return reportProbe();
    return policy::failed;
}catch(...){return policy::failed;}}
