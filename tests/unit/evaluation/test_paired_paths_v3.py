import numpy as np
from latmove_tgn.contracts import AlertEdge,GroundTruthPath,SuspiciousPath
from latmove_tgn.evaluation.paired_v3 import paired_ap_difference,paired_scenario_path_difference


def test_complete_paths_against_empty_control_have_unit_difference():
    truth=[];predicted=[]
    for i in range(3):
        ids=(str(2*i),str(2*i+1))
        truth.append(GroundTruthPath(str(i),str(i),'heldout',ids,2*i))
        edges=tuple(AlertEdge(e,2*i+j,f'H{j}',f'H{j+1}',.9,.8) for j,e in enumerate(ids))
        predicted.append(SuspiciousPath(str(i),edges,.9,'mean'))
    result=paired_scenario_path_difference([tuple(predicted)],[()],truth,repetitions=100)
    assert all(row['mean']==1 and row['ci95']==[1,1] for row in result['differences'].values())


def test_paired_ap_matches_hand_calculation_with_ties():
    labels=np.array([1,0,1,0]);a=np.array([.9,.9,.1,.1]);b=np.array([.9,.1,.8,.2])
    result=paired_ap_difference(labels,a,b,np.array([0,0,86400,86400]),repetitions=100)
    assert result['mean_ap_difference']==-.5
    np.testing.assert_allclose(result['ci95'],[-.5,-.5])
