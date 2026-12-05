# Copyright (C) 2019 Misha Gusarov <dottedmag@dottedmag.net>
#
# pychm is free software; you can redistribute it and/or
# modify it under the terms of the GNU General Public License as
# published by the Free Software Foundation; either version 2 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# General Public License for more details.
#
# You should have received a copy of the GNU General Public
# License along with this program; see the file licenses/COPYING.md.  If not,
# write to the Free Software Foundation, Inc., 59 Temple Place - Suite 330,
# Boston, MA 02111-1307, USA

from . import _chmlib

def get_lcid(f):
    try:
        lcid = _chmlib._archive(f).metadata().lcid
    except OSError:
        return None
    return (lcid,) if lcid is not None else None

def search(f, text, whole_words, titles_only):
    if not is_searchable(f):
        return False
    d = {}
    def cb(topic, url):
        d[topic] = url
    ret = _chmlib.search(f, text, whole_words, titles_only, cb)
    return ret, d

def is_searchable(chmfile):
    return _chmlib.is_searchable(chmfile)
