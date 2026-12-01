{
    "name": "Starter Cats",
    "summary": "Contoh modul Odoo 17: model, security, view, data, dan test",
    "version": "17.0.1.0.0",
    "license": "LGPL-3",
    "author": "IF3141",
    "category": "Tools",
    "depends": ["base", "mail"],
    "application": True,
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/cat_type_views.xml",
        "views/cat_views.xml",
        "views/menus.xml",
        "data/seed_data.xml",
    ],
    "demo": ["demo/demo.xml"],
}
