"""EUDAMED PRRC Crawler package.

Public-data crawler for the European Databank on Medical Devices (EUDAMED):
search economic operators (actors) and extract, per actor, the
"Person Responsible for Regulatory Compliance" (P.R.R.C.) contacts.
"""
__version__ = "1.1.0"
__all__ = ["client", "api", "crawler", "classify", "export"]
