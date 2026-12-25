#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "policy.h"
#include <cassert>
#include <cstdio>
int main(){using namespace policy;
    Node v; v.ids={L"ROOT\\MttVDD"}; v.present=v.signedInf=v.identity=true; v.setupClass=SetupClass::display; v.status=8; v.problem=0;
    Node other=v; other.ids={L"ROOT\\PARSECVDDA",L"PCI\\VEN_1234"};
    assert(assess({})==absent && assess({other})==absent);
    assert(assess({other,v})==ready && assess({v,v})==blocked);
    assert(inspect({other}).candidates==0);
    assert(inspect({v,v}).candidates==2 && inspect({v,v}).issue==Issue::duplicate);
    Node bad=v; bad.ids={L"MttVDD"}; assert(assess({bad})==blocked);
    bad=v;bad.present=false;assert(assess({bad})==absent && assess({bad,v})==ready && assess({v,bad})==ready && assess({bad,v,v})==blocked);
    assert(inspect({other,bad}).candidates==1 && inspect({other,bad}).issue==Issue::notPresent && inspect({bad,v}).candidates==1);
    bad=v;bad.setupClass=SetupClass::other; assert(assess({bad})==blocked);
    bad=v;bad.signedInf=false; assert(assess({bad})==blocked);
    assert(inspect({bad}).issue==Issue::infVerification);
    bad=v;bad.identity=false; assert(assess({bad})==blocked);
    assert(inspect({bad}).issue==Issue::identity);
    bad=v;bad.problem=22; assert(assess({bad})==blocked);
    assert(inspect({bad}).issue==Issue::deviceProblem);
    bad=v;bad.status=0; assert(assess({bad})==blocked);
    bad=v;bad.status=0x108; assert(assess({bad})==restart);
    bad=v;bad.problem=14; assert(assess({bad})==restart);
    // Regression: LG gram 0.1.1 had one present, unclassified root node,
    // missing driver metadata, no reported problem and no DN_STARTED.
    // Additional fixture evidence stands in for positive native reads that the
    // 0.1.1 log did not record. Unknown properties must not qualify.
    Node observed; observed.ids={L"Root\\MttVDD"}; observed.present=true;
    observed.instance=L"ROOT\\DISPLAY\\0000"; observed.rootEnumerator=true;
    observed.setupClass=SetupClass::unclassified;
    observed.binding.fill(Evidence::missing);
    observed.problem=0; observed.status=0x01802001;
    static_assert(unbound==19);
    const auto actual=assess({observed});
    if(actual!=19)std::fprintf(stderr,"LG gram unbound regression: expected 19, got %d\n",actual);
    assert(actual==unbound);
    assert(assess({other,observed})==unbound);
    assert(assess({observed,observed})==blocked && assess({observed,v})==blocked);
    for (size_t i=0;i<observed.binding.size();++i) {
        bad=observed; bad.binding[i]=Evidence::present; assert(assess({bad})==blocked);
        bad=observed; bad.binding[i]=Evidence::unknown; assert(assess({bad})==blocked);
    }
    bad=observed; bad.setupClass=SetupClass::unknown; assert(assess({bad})==blocked);
    bad=observed; bad.setupClass=SetupClass::other; assert(assess({bad})==blocked);
    bad=observed; bad.present=false; assert(assess({bad})==absent);
    bad=observed; bad.ids={L"MttVDD"}; assert(assess({bad})==blocked);
    bad=observed; bad.ids.push_back(L"ROOT\\Another"); assert(assess({bad})==blocked);
    bad=observed; bad.ids={L"SWD\\MttVDD"}; assert(assess({bad})==blocked);
    bad=observed; bad.ids={L"SWD\\Other"}; bad.compatibleIds={L"Root\\MttVDD"}; assert(assess({bad})==blocked);
    bad=observed; bad.ids={L"ROOT\\MttVDD\\0000"}; assert(assess({bad})==blocked);
    bad=observed; bad.ids.clear(); bad.instance=L"ROOT\\MttVDD\\0000"; assert(assess({bad})==blocked);
    bad=observed; bad.instance=L"SWD\\DISPLAY\\0000"; assert(assess({bad})==blocked);
    bad=observed; bad.instance=L"ROOT\\DISPLAY\\"; assert(assess({bad})==blocked);
    bad=observed; bad.instance.clear(); assert(assess({bad})==blocked);
    bad=observed; bad.rootEnumerator=false; assert(assess({bad})==blocked);
    bad=observed; bad.problem=~0ul; assert(assess({bad})==blocked);
    bad=observed; bad.problem=14; assert(assess({bad})==blocked);
    bad=observed; bad.problem=22; assert(assess({bad})==blocked);
    bad=observed; bad.status&=~1ul; assert(assess({bad})==blocked);
    for(const unsigned long flag:{0x2ul,0x8ul,0x100ul,0x400ul,0x8000ul,0x40000ul}) {
        bad=observed; bad.status|=flag; assert(assess({bad})==blocked);
    }
    bad=observed; bad.status=~0ul; assert(assess({bad})==blocked);
    bad=v; bad.status=0x108; assert(assess({bad})==restart); // DN_NEED_RESTART, not DN_HARDWARE_ENUM.
    bad=v; bad.status=0x88; assert(assess({bad})==ready);
    bad=v; bad.status|=DN_HAS_PROBLEM; assert(assess({bad})==blocked);
    bad=v; bad.status|=DN_PRIVATE_PROBLEM; assert(assess({bad})==blocked);

    // Any official MttVDD release is acceptable; health and signer are checked
    // separately. 26.12.3.103 is the release that works on the LG gram.
    assert(officialDriver(L"MikeTheTech",L"11.30.4.434"));
    assert(officialDriver(L"MikeTheTech",L"26.12.3.103"));
    assert(!officialDriver(L"Parsec",L"26.12.3.103"));
    assert(!officialDriver(L"",L"26.12.3.103") && !officialDriver(L"MikeTheTech",L""));
    // The publisher may be valid without being in the TrustedPublisher store.
    assert(officialSigner(true,0,L"SignPath Foundation"));
    assert(officialSigner(false,ERROR_AUTHENTICODE_TRUSTED_PUBLISHER,L"SignPath Foundation"));
    assert(officialSigner(false,ERROR_AUTHENTICODE_TRUST_NOT_ESTABLISHED,L"SignPath Foundation"));
    assert(!officialSigner(false,ERROR_AUTHENTICODE_TRUST_NOT_ESTABLISHED,L"Someone Else"));
    assert(!officialSigner(false,ERROR_NO_CATALOG_FOR_OEM_INF,L"SignPath Foundation"));
    puts("driver policy assertions passed");
}
