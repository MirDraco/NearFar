#pragma once
#include <windows.h>
#include <cfg.h>
#include <setupapi.h>
#include <algorithm>
#include <array>
#include <string>
#include <vector>
#include <cwchar>

namespace policy {
enum State { ready=0, absent=10, blocked=11, restart=12, failed=15, untrusted=16, tokenUnsafe=17, unbound=19 };
enum class SetupClass { unknown, unclassified, display, other };
enum class Evidence { unknown, missing, present };
struct Node {
    std::vector<std::wstring> ids, compatibleIds;
    std::wstring instance;
    bool present=false, signedInf=false, identity=false;
    bool rootEnumerator=false;
    SetupClass setupClass=SetupClass::unknown;
    std::array<Evidence,5> binding{}; // Driver software key, INF, provider, version, service.
    unsigned long problem=~0ul, status=0;
};
inline bool eq(const std::wstring& a, const wchar_t* b) {return !_wcsicmp(a.c_str(),b);}
inline constexpr wchar_t rootHardwareId[]=L"Root\\MttVDD";
inline bool root(const Node& n) {for(const auto& id:n.ids) if(eq(id,rootHardwareId)) return true; return false;}
// Do not pin a release: users install and update the official driver themselves.
inline bool officialDriver(const std::wstring& provider,const std::wstring& version) {
    return eq(provider,L"MikeTheTech") && !version.empty();
}
// Detection only: a valid SignPath signature counts even when that publisher is
// not in the machine's TrustedPublisher store.
inline bool officialSigner(bool verified,DWORD error,const std::wstring& name) {
    return (verified || error==ERROR_AUTHENTICODE_TRUSTED_PUBLISHER || error==ERROR_AUTHENTICODE_TRUST_NOT_ESTABLISHED) &&
           eq(name,L"SignPath Foundation");
}

inline bool candidate(const Node& n) {
    const auto matches=[](const std::wstring& id){
        for(size_t pos=0;pos<id.size();){
            const auto end=id.find(L'\\',pos);
            if(eq(id.substr(pos,end==id.npos ? end : end-pos),L"MttVDD"))return true;
            if(end==id.npos)break;
            pos=end+1;
        }
        return false;
    };
    return matches(n.instance) || std::any_of(n.ids.begin(),n.ids.end(),matches) ||
           std::any_of(n.compatibleIds.begin(),n.compatibleIds.end(),matches);
}
inline bool rootInstance(const std::wstring& id) {
    const auto end=id.find(L'\\',5);
    return id.size()>5 && !_wcsnicmp(id.c_str(),L"ROOT\\",5) &&
           end!=id.npos && end>5 && end+1<id.size() && id.find(L'\\',end+1)==id.npos;
}
inline bool unboundStatus(const Node& n) {
    // Evidence-bounded: accept ROOT and the benign bits observed on the unbound node.
    constexpr unsigned long allowed=DN_ROOT_ENUMERATED|DN_DISABLEABLE|DN_NT_ENUMERATOR|DN_NT_DRIVER;
    return n.problem==0 && (n.status & DN_ROOT_ENUMERATED) && !(n.status & ~allowed);
}
inline bool unboundIdentity(const Node& n) {
    return n.present && n.ids.size()==1 && root(n) && n.compatibleIds.empty() && n.rootEnumerator && rootInstance(n.instance) &&
           unboundStatus(n) && std::all_of(n.binding.begin(),n.binding.end(),
                                          [](Evidence e){return e==Evidence::missing;});
}

enum class Issue { none, duplicate, unexpectedId, notPresent, wrongClass, identity,
                   infVerification, deviceProblem, notStarted, unboundUnverified };
struct Inspection { State state; size_t candidates; Issue issue; unsigned long problem=~0ul; };
inline Inspection inspect(const std::vector<Node>& nodes) {
    // Disconnected leftovers never hide a connected device.
    const Node* selected=nullptr;
    size_t count=0, leftovers=0;
    for(const auto& n:nodes) {
        if(!candidate(n)) continue;
        if(!n.present) {++leftovers;continue;}
        ++count;
        selected=&n;
    }
    if(!selected) return {absent,leftovers,leftovers ? Issue::notPresent : Issue::none};
    if(count!=1) return {blocked,count,Issue::duplicate};
    const auto& n=*selected;
    if(!root(n)) return {blocked,count,Issue::unexpectedId};
    if(n.setupClass==SetupClass::unclassified) {
        if(!unboundIdentity(n))return {blocked,count,Issue::unboundUnverified,n.problem};
        return {unbound,count,Issue::none};
    }
    if(n.setupClass!=SetupClass::display) return {blocked,count,Issue::wrongClass};
    if(!n.identity) return {blocked,count,Issue::identity};
    if(!n.signedInf) return {blocked,count,Issue::infVerification};
    if(n.problem==CM_PROB_NEED_RESTART || (n.status & DN_NEED_RESTART)) return {restart,count,Issue::none,n.problem};
    if(n.problem || (n.status & (DN_HAS_PROBLEM|DN_PRIVATE_PROBLEM))) return {blocked,count,Issue::deviceProblem,n.problem};
    if(!(n.status & DN_STARTED)) return {blocked,count,Issue::notStarted};
    return {ready,count,Issue::none};
}
inline State assess(const std::vector<Node>& nodes) {return inspect(nodes).state;}
inline const wchar_t* issueName(Issue issue) {
    switch(issue) {
        case Issue::none: return L"none";
        case Issue::duplicate: return L"multiple-matching-devices";
        case Issue::unexpectedId: return L"unexpected-mttvdd-hardware-id";
        case Issue::notPresent: return L"matching-device-not-present";
        case Issue::wrongClass: return L"not-a-display-adapter";
        case Issue::identity: return L"provider-version-or-status-unverified";
        case Issue::infVerification: return L"installed-inf-or-signer-unverified";
        case Issue::deviceProblem: return L"device-problem-code";
        case Issue::notStarted: return L"device-not-started";
        case Issue::unboundUnverified: return L"unbound-device-evidence-incomplete";
    }
    return L"unknown";
}
}
