"""Inclui recursos do próprio kit sem buscar código externo durante a instalação."""

from pathlib import Path
from runpy import run_path

from setuptools import setup
from setuptools.command.build_py import build_py
from setuptools.command.sdist import sdist


def copy_resources(root):
    relative = Path("quality_gates/adoption")
    source = Path(__file__).parent / relative / "data.py"
    for name, data in run_path(str(source))["bundle"]():
        file = Path(root) / relative / name
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_bytes(data)


class Build(build_py):
    def run(self):
        super().run()
        copy_resources(self.build_lib)


class Source(sdist):
    def make_release_tree(self, base_dir, files):
        super().make_release_tree(base_dir, files)
        copy_resources(base_dir)


setup(cmdclass={"build_py": Build, "sdist": Source})
