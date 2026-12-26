microcode = """
def macroop AESENC_XMM_XMM {
    aesround ufp3, xmml, xmmh, ext=0, size=8
    aesround ufp4, xmml, xmmh, ext=4, size=8
    mxor xmml, ufp3, xmmlm
    mxor xmmh, ufp4, xmmhm
};

def macroop AESENCLAST_XMM_XMM {
    aesround ufp3, xmml, xmmh, ext=2, size=8
    aesround ufp4, xmml, xmmh, ext=6, size=8
    mxor xmml, ufp3, xmmlm
    mxor xmmh, ufp4, xmmhm
};

def macroop AESDEC_XMM_XMM {
    aesround ufp3, xmml, xmmh, ext=1, size=8
    aesround ufp4, xmml, xmmh, ext=5, size=8
    mxor xmml, ufp3, xmmlm
    mxor xmmh, ufp4, xmmhm
};

def macroop AESDECLAST_XMM_XMM {
    aesround ufp3, xmml, xmmh, ext=3, size=8
    aesround ufp4, xmml, xmmh, ext=7, size=8
    mxor xmml, ufp3, xmmlm
    mxor xmmh, ufp4, xmmhm
};

def macroop AESIMC_XMM_XMM {
    aesimc ufp3, xmmlm, size=8
    aesimc ufp4, xmmhm, size=8
    movfp xmml, ufp3, dataSize=8
    movfp xmmh, ufp4, dataSize=8
};

def macroop AESKEYGENASSIST_XMM_XMM_I {
    aeskeygen ufp3, xmmlm, ext="IMMEDIATE & mask(8)", size=8
    aeskeygen ufp4, xmmhm, ext="IMMEDIATE & mask(8)", size=8
    movfp xmml, ufp3, dataSize=8
    movfp xmmh, ufp4, dataSize=8
};

def macroop AESENC_XMM_M {
    ldfp ufp1, seg, sib, "DISPLACEMENT", dataSize=8
    ldfp ufp2, seg, sib, "DISPLACEMENT + 8", dataSize=8
    aesround ufp3, xmml, xmmh, ext=0, size=8
    aesround ufp4, xmml, xmmh, ext=4, size=8
    mxor xmml, ufp3, ufp1
    mxor xmmh, ufp4, ufp2
};

def macroop AESENCLAST_XMM_M {
    ldfp ufp1, seg, sib, "DISPLACEMENT", dataSize=8
    ldfp ufp2, seg, sib, "DISPLACEMENT + 8", dataSize=8
    aesround ufp3, xmml, xmmh, ext=2, size=8
    aesround ufp4, xmml, xmmh, ext=6, size=8
    mxor xmml, ufp3, ufp1
    mxor xmmh, ufp4, ufp2
};

def macroop AESDEC_XMM_M {
    ldfp ufp1, seg, sib, "DISPLACEMENT", dataSize=8
    ldfp ufp2, seg, sib, "DISPLACEMENT + 8", dataSize=8
    aesround ufp3, xmml, xmmh, ext=1, size=8
    aesround ufp4, xmml, xmmh, ext=5, size=8
    mxor xmml, ufp3, ufp1
    mxor xmmh, ufp4, ufp2
};

def macroop AESDECLAST_XMM_M {
    ldfp ufp1, seg, sib, "DISPLACEMENT", dataSize=8
    ldfp ufp2, seg, sib, "DISPLACEMENT + 8", dataSize=8
    aesround ufp3, xmml, xmmh, ext=3, size=8
    aesround ufp4, xmml, xmmh, ext=7, size=8
    mxor xmml, ufp3, ufp1
    mxor xmmh, ufp4, ufp2
};

def macroop AESIMC_XMM_M {
    ldfp ufp1, seg, sib, "DISPLACEMENT", dataSize=8
    ldfp ufp2, seg, sib, "DISPLACEMENT + 8", dataSize=8
    aesimc ufp3, ufp1, size=8
    aesimc ufp4, ufp2, size=8
    movfp xmml, ufp3, dataSize=8
    movfp xmmh, ufp4, dataSize=8
};

def macroop AESKEYGENASSIST_XMM_M_I {
    ldfp ufp1, seg, sib, "DISPLACEMENT", dataSize=8
    ldfp ufp2, seg, sib, "DISPLACEMENT + 8", dataSize=8
    aeskeygen ufp3, ufp1, ext="IMMEDIATE & mask(8)", size=8
    aeskeygen ufp4, ufp2, ext="IMMEDIATE & mask(8)", size=8
    movfp xmml, ufp3, dataSize=8
    movfp xmmh, ufp4, dataSize=8
};

def macroop AESENC_XMM_P {
    rdip t7
    ldfp ufp1, seg, riprel, "DISPLACEMENT", dataSize=8
    ldfp ufp2, seg, riprel, "DISPLACEMENT + 8", dataSize=8
    aesround ufp3, xmml, xmmh, ext=0, size=8
    aesround ufp4, xmml, xmmh, ext=4, size=8
    mxor xmml, ufp3, ufp1
    mxor xmmh, ufp4, ufp2
};

def macroop AESENCLAST_XMM_P {
    rdip t7
    ldfp ufp1, seg, riprel, "DISPLACEMENT", dataSize=8
    ldfp ufp2, seg, riprel, "DISPLACEMENT + 8", dataSize=8
    aesround ufp3, xmml, xmmh, ext=2, size=8
    aesround ufp4, xmml, xmmh, ext=6, size=8
    mxor xmml, ufp3, ufp1
    mxor xmmh, ufp4, ufp2
};

def macroop AESDEC_XMM_P {
    rdip t7
    ldfp ufp1, seg, riprel, "DISPLACEMENT", dataSize=8
    ldfp ufp2, seg, riprel, "DISPLACEMENT + 8", dataSize=8
    aesround ufp3, xmml, xmmh, ext=1, size=8
    aesround ufp4, xmml, xmmh, ext=5, size=8
    mxor xmml, ufp3, ufp1
    mxor xmmh, ufp4, ufp2
};

def macroop AESDECLAST_XMM_P {
    rdip t7
    ldfp ufp1, seg, riprel, "DISPLACEMENT", dataSize=8
    ldfp ufp2, seg, riprel, "DISPLACEMENT + 8", dataSize=8
    aesround ufp3, xmml, xmmh, ext=3, size=8
    aesround ufp4, xmml, xmmh, ext=7, size=8
    mxor xmml, ufp3, ufp1
    mxor xmmh, ufp4, ufp2
};

def macroop AESIMC_XMM_P {
    rdip t7
    ldfp ufp1, seg, riprel, "DISPLACEMENT", dataSize=8
    ldfp ufp2, seg, riprel, "DISPLACEMENT + 8", dataSize=8
    aesimc ufp3, ufp1, size=8
    aesimc ufp4, ufp2, size=8
    movfp xmml, ufp3, dataSize=8
    movfp xmmh, ufp4, dataSize=8
};

def macroop AESKEYGENASSIST_XMM_P_I {
    rdip t7
    ldfp ufp1, seg, riprel, "DISPLACEMENT", dataSize=8
    ldfp ufp2, seg, riprel, "DISPLACEMENT + 8", dataSize=8
    aeskeygen ufp3, ufp1, ext="IMMEDIATE & mask(8)", size=8
    aeskeygen ufp4, ufp2, ext="IMMEDIATE & mask(8)", size=8
    movfp xmml, ufp3, dataSize=8
    movfp xmmh, ufp4, dataSize=8
};
"""
