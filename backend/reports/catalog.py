"""Report tags and the offices they belong to.

Routing is a property of the tag, not of a report, so the whole mapping is one
readable table. A student picks one or more tags; the backend takes the union of
the offices those tags belong to and routes the report there. Nothing about the
routing is configurable from an administration screen, and nothing about it is
decided in the browser.

The first office listed for the first selected tag becomes the **owning**
department: the one responsible for the case and the only one that can change
its status. The other offices are involved from the start and take part in the
conversation, which is how a concern that genuinely spans two offices (for
example bullying, which is both welfare and student affairs) reaches both
without anybody having to request it.

Editing this file and running ``manage.py migrate`` (which re-runs the catalog
sync) is all a new tag or a changed mapping needs.
"""

from accounts.departments import Department

# slug, name, icon, order, departments (the first is the owning office)
CATEGORY_CATALOG = (
    (
        "bullying",
        "Bullying",
        "people",
        1,
        (Department.GUIDANCE, Department.OSAS),
    ),
    (
        "harassment",
        "Harassment",
        "megaphone",
        2,
        (Department.GAD, Department.GUIDANCE),
    ),
    (
        "discrimination",
        "Discrimination",
        "people",
        3,
        (Department.GAD, Department.OSAS),
    ),
    (
        "violence-or-threats",
        "Violence or Threats",
        "alert",
        4,
        (Department.OSAS, Department.GUIDANCE),
    ),
    (
        "academic-concerns",
        "Academic Concerns",
        "chat",
        5,
        (Department.REGISTRAR, Department.DEANS),
    ),
    (
        "personnel-concerns",
        "Teacher or Personnel Concerns",
        "chat",
        6,
        (Department.DEANS,),
    ),
    (
        "facility-safety",
        "Facility and Safety Concerns",
        "alert",
        7,
        (Department.OSAS,),
    ),
    (
        "other",
        "Other School-Related Concerns",
        "chat",
        8,
        (Department.OSAS,),
    ),
)

CATEGORY_SLUGS = tuple(entry[0] for entry in CATEGORY_CATALOG)

# slug -> (name, icon, order, departments). The departments here are only the
# initial routing: it is copied into CategoryDepartment on migrate and can then
# be changed from the Departments page.
CATEGORY_MAP = {
    slug: {"name": name, "icon": icon, "order": order, "departments": departments}
    for slug, name, icon, order, departments in CATEGORY_CATALOG
}


def departments_for_slugs(slugs):
    """Every office a set of tags concerns, in a stable order.

    The stored routing wins, so an administrator's assignment is what routes a
    new report. ``Category.departments`` falls back to the catalogue when a tag
    has no stored rows yet.
    """
    from reports.models import Category

    ordered = []
    found = {
        category.slug: category
        for category in Category.objects.filter(slug__in=list(slugs)).prefetch_related(
            "routing"
        )
    }
    for slug in slugs:
        category = found.get(slug)
        if category is None:
            continue
        for department in category.departments:
            if department not in ordered:
                ordered.append(department)
    return ordered


def routing_for(slugs, staff_involved=False):
    """Resolve the owning office and the involved offices for a report.

    A report involving school personnel is a Dean's Office case whatever its
    tags. A case the Dean's Office owns goes to the Dean's Office alone: no
    other office is involved, so no other office can read it.
    """
    tagged = departments_for_slugs(slugs)
    if staff_involved or (tagged and tagged[0] == Department.DEANS):
        return Department.DEANS, [Department.DEANS]
    if not tagged:
        return Department.OSAS, [Department.OSAS]
    return tagged[0], tagged
