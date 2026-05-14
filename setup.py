"""Setup script for Hightouch Databricks Plugin."""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as f:
    long_description = f.read()

setup(
    name="hightouch-databricks-plugin",
    version="1.0.0",
    author="Databricks",
    author_email="pravin.varmadbrx@gmail.com",
    description="Native Hightouch integration for Databricks Workflows - Lakeflow sensor and functions",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/pravin-varma_data/hightouch",
    packages=find_packages(where="src"),
    package_dir={"": "src"},
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Topic :: Software Development :: Libraries :: Python Modules",
        "License :: OSI Approved :: Apache Software License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
    ],
    python_requires=">=3.8",
    install_requires=[
        "requests>=2.31.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.4.0",
            "pytest-cov>=4.1.0",
            "pytest-mock>=3.11.1",
            "black>=23.0.0",
            "flake8>=6.0.0",
            "mypy>=1.5.0",
        ],
    },
    keywords=[
        "hightouch",
        "databricks",
        "reverse-etl",
        "lakeflow",
        "sensor",
        "workflow",
        "data-activation",
    ],
)
