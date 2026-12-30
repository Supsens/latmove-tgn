import pytest
from scripts.phase3_submission_verify import junit, safe_names


def test_suite_result_does_not_count_skips_as_pass(tmp_path):
    p=tmp_path/"report.xml"
    p.write_text('<testsuites><testsuite tests="4" failures="0" errors="0" skipped="1" time="3.5"><testcase/><testcase/><testcase/><testcase><skipped/></testcase></testsuite></testsuites>')
    assert junit(p)["passed"]==3 and junit(p)["skipped"]==1
    p.write_text('<testsuites><testsuite tests="2" failures="1" errors="0" skipped="0" time="2"/></testsuites>')
    with pytest.raises(ValueError): junit(p)


def test_unsafe_zip_names_fail_closed():
    safe_names(["main.tex","assets/figure.png"])
    for names in [["../hidden"],["C:/data"],["broken\\..\\secret"],["A.txt","a.TXT"]]:
        with pytest.raises(ValueError): safe_names(names)


def test_a_result_tree_is_not_its_own_independent_rebuild(tmp_path):
    from scripts.phase3_submission_verify import distinct
    with pytest.raises(ValueError,match="distinct"):
        distinct(tmp_path,tmp_path/".")
