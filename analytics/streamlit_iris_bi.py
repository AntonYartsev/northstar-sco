"""DPI-I-710: run IRIS BI analyses and inspect dashboards from Streamlit."""
import os
import streamlit as st
from iris_bi import IrisBI, mdx_cells, mdx_table

st.set_page_config(page_title="Northstar | IRIS BI in Streamlit", layout="wide")
st.title("Northstar | IRIS BI in Streamlit")
st.caption("DPI-I-710 Community Idea candidate. IRIS BI executes the analysis; Streamlit renders the returned BI result read-only.")

required=("HR_SCO_ORIGIN","HR_SCO_USER","HR_SCO_PASSWORD")
if not all(os.environ.get(k) for k in required):
    st.info("IRIS BI unavailable. Configure the server-side SCO connection; credentials are never sent to the browser.")
    st.stop()

namespace=os.environ.get("HR_SCO_NAMESPACE","SC")
bi=IrisBI(os.environ["HR_SCO_ORIGIN"],namespace,os.environ["HR_SCO_USER"],os.environ["HR_SCO_PASSWORD"])

st.subheader("Saved IRIS BI dashboards")
if st.button("Read dashboard catalogue"):
    try:
        catalogue=bi.dashboards()
        st.session_state["iris_bi_dashboards"]=catalogue
    except Exception as exc:
        st.error("IRIS BI dashboard catalogue unavailable: "+type(exc).__name__)
catalogue=st.session_state.get("iris_bi_dashboards")
if catalogue:
    st.json(catalogue)

st.subheader("Run an IRIS BI analysis")
st.caption("The MDX is executed by IRIS BI through /api/deepsee/v3/<namespace>/Data/MDXExecute. Streamlit does not recalculate the result.")
default=os.environ.get("HR_IRIS_BI_MDX","")
query=st.text_area("MDX analysis",value=default,placeholder="SELECT ... FROM [Cube]")
if st.button("Run IRIS BI analysis"):
    try:
        document=bi.mdx(query)
        _,info=mdx_cells(document)
        st.session_state["iris_bi_result"]=(mdx_table(document),info)
    except Exception as exc:
        st.session_state.pop("iris_bi_result",None)
        st.error("IRIS BI analysis unavailable: "+type(exc).__name__)
result=st.session_state.get("iris_bi_result")
if result:
    rows,info=result
    st.caption("Cube: "+str(info.get("Cube") or "unreported")+" | IRIS BI query: "+str(info.get("QueryID") or "unreported"))
    if info.get("ResultsComplete")==0:
        st.warning("IRIS BI result incomplete: the query is still pending, values below may be partial. Run the analysis again later.")
    st.dataframe(rows,width="stretch",hide_index=True)
