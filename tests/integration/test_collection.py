import chm.chm as sut

PATH1 = 'tests/integration/combined.chm'
PATH2 = 'tests/integration/combined2.chm'

# combined.chm contains /Untitled1.htm, /Untitled2.htm, an Index, and no TOC.
# combined2.chm contains /Untitled2.htm, a TOC, and no Index.

def test_duplicate_object1():
    '''Verify the last file's version of a duplicate object is used.'''
    collection = sut.CHMCollection()
    assert collection.LoadFiles(PATH1, PATH2) == 1
    res1, ui1, file1 = collection.ResolveObject(b'/Untitled1.htm')
    res2, ui2, file2 = collection.ResolveObject(b'/Untitled2.htm')
    assert res1 == 0
    assert file1 == collection.files[0]
    assert res2 == 0
    assert file2 == collection.files[1]
    size1, content1 = file1.RetrieveObject(ui1)
    size2, content2 = file2.RetrieveObject(ui2)
    assert size1 == 211
    assert 'Hello, world' in content1.decode()
    assert size2 == 199
    assert 'Two' in content2.decode()

def test_duplicate_object2():
    '''Verify the last file's version of a duplicate object is used,
    while not affecting the result of a nonduplicate object.
    '''
    collection = sut.CHMCollection()
    assert collection.LoadFiles(PATH2, PATH1) == 1
    res1, ui1, file1 = collection.ResolveObject(b'/Untitled1.htm')
    res2, ui2, file2 = collection.ResolveObject(b'/Untitled2.htm')
    assert res1 == 0
    assert file1 == collection.files[1]
    assert res2 == 0
    assert file2 == collection.files[1]
    size1, content1 = file1.RetrieveObject(ui1)
    size2, content2 = file2.RetrieveObject(ui2)
    assert size1 == 211
    assert 'Hello, world' in content1.decode()
    assert size2 == 199
    assert 'Two' in content2.decode()

def test_resolve1():
    '''Verify nonduplicate objects are correctly resolved regardless
    of load order.'''
    collection = sut.CHMCollection()
    assert collection.LoadFiles(PATH1, PATH2) == 1
    res1, ui1, file1 = collection.ResolveObject(b'/Index.hhk')
    res2, ui2, file2 = collection.ResolveObject(b'/Table of Contents2.hhc')
    res3, _, file3 = collection.ResolveObject(b'/does not exist.hhk')
    assert res1 == 0
    assert file1 == collection.files[0]
    assert res2 == 0
    assert file2 == collection.files[1]
    assert res3 == 1
    assert file3 == None
    size1, content1 = file1.RetrieveObject(ui1)
    size2, content2 = file2.RetrieveObject(ui2)
    assert size1 == 464
    assert 'Untitled1.htm' in content1.decode()
    assert size2 == 424
    assert 'Untitled2.htm' in content2.decode()

def test_resolve2():
    '''Verify nonduplicate objects are correctly resolved regardless
    of load order.'''
    collection = sut.CHMCollection()
    assert collection.LoadFiles(PATH2, PATH1) == 1
    res1, ui1, file1 = collection.ResolveObject(b'/Index.hhk')
    res2, ui2, file2 = collection.ResolveObject(b'/Table of Contents2.hhc')
    res3, _, file3 = collection.ResolveObject(b'/does not exist.hhk')
    assert res1 == 0
    assert file1 == collection.files[1]
    assert res2 == 0
    assert file2 == collection.files[0]
    assert res3 == 1
    assert file3 == None
    size1, content1 = file1.RetrieveObject(ui1)
    size2, content2 = file2.RetrieveObject(ui2)
    assert size1 == 464
    assert 'Untitled1.htm' in content1.decode()
    assert size2 == 424
    assert 'Untitled2.htm' in content2.decode()

def test_topics1():
    '''Verify the topics tree is returned regardless of load order.'''
    collection = sut.CHMCollection()
    assert collection.LoadFiles(PATH1, PATH2) == 1
    tree = collection.GetTopicsTree()
    assert len(tree) == 424

def test_topics2():
    '''Verify the topics tree is returned regardless of load order.'''
    collection = sut.CHMCollection()
    assert collection.LoadFiles(PATH2, PATH1) == 1
    tree = collection.GetTopicsTree()
    assert len(tree) == 424

def test_index1():
    '''Verify the index is returned regardless of load order.'''
    collection = sut.CHMCollection()
    assert collection.LoadFiles(PATH1, PATH2) == 1
    index = collection.GetIndex()
    assert len(index) == 464

def test_index2():
    '''Verify the index is returned regardless of load order.'''
    collection = sut.CHMCollection()
    assert collection.LoadFiles(PATH2, PATH1) == 1
    index = collection.GetIndex()
    assert len(index) == 464

def test_lcid():
    '''Use the last component with a recognized locale.'''
    collection = sut.CHMCollection()
    assert collection.LoadFiles(PATH1, PATH2) == 1
    collection.files[0].lcid = 0x0414
    collection.files[1].lcid = 0xffff
    assert collection.GetLCID() == (b'iso8859_1', b'Norwegian_Bokmal', b'Western Europe & US')

    collection.files[1].lcid = 0x042a
    assert collection.GetLCID() == (None, b'Vietnamese', b'Vietnamese')

def test_single1():
    '''Verify the TOC/Index aren't incorrectly reported for a single file.'''
    collection = sut.CHMCollection()
    assert collection.LoadFiles(PATH1) == 1
    assert collection.GetIndex() is not None
    assert collection.GetTopicsTree() is None

def test_single2():
    '''Verify the TOC/Index aren't incorrectly reported for a single file.'''
    collection = sut.CHMCollection()
    assert collection.LoadFiles(PATH2) == 1
    assert collection.GetIndex() is None
    assert collection.GetTopicsTree() is not None

def test_close():
    '''Verify all files in a collection get closed.'''
    collection = sut.CHMCollection()
    assert collection.LoadFiles(PATH1, PATH2) == 1
    files = collection.files
    collection.CloseFiles()
    assert files[0].file is None
    assert files[1].file is None

def test_open_failure():
    '''Verify a collection remains unloaded if one file doesn't open.'''
    collection = sut.CHMCollection()
    assert collection.LoadFiles(PATH1, 'nonexistent.chm', PATH2) == 0
    assert collection.files == []
    assert collection.file is None


def test_search_uses_index_from_companion():
    collection = sut.CHMCollection()
    assert collection.LoadFiles(PATH1, PATH2) == 1
    try:
        assert collection.IsSearchable()
        assert collection.Search(b'hello') == (1, {b'Untitled': b'Untitled1.htm'})
    finally:
        collection.CloseFiles()
