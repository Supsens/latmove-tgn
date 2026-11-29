# Rebuilding the article

Extract the LaTeX source ZIP and run pdfLaTeX on main.tex twice. The archive contains the typeset exhibits and all measurement tables used by the exhibit generator. To recreate those exhibits, run the following from the extracted directory with Python 3.11 and Matplotlib installed.

~~~text
python exhibits.py evidence --out .
pdflatex main.tex
pdflatex main.tex
~~~

In the project checkout, run the following from the project root using the existing Python environment and MiKTeX.

~~~powershell
.venv/Scripts/python paper/continuity-edition/build.py
~~~

The checkout builder regenerates the graphic and numerical text, packages the source, compiles a fresh extraction, and checks for missing references and page overflow. The methods and complete results are in the continuity edition's evidence directory. The initial eight simulator draws, the sixteen fresh draws, and the chronological LANL sample have different roles and appear separately in the paper.
