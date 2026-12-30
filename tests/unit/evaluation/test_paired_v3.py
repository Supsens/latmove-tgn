import numpy as np
from latmove_tgn.evaluation.paired_v3 import paired_ap_difference


def test_paired_identical_predictions_have_zero_difference_and_interval():
    y=np.array([0,1,0,1,1,0]);s=np.array([[.2,.8,.5,.9,.6,.3],[.1,.7,.3,.8,.6,.4]])
    result=paired_ap_difference(y,s,s,np.arange(6)*86400,repetitions=30)
    assert result['mean_ap_difference']==0
    assert result['ci95']==[0,0]
