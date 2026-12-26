package io.github.holycritical.u3dconverter;

import android.content.ContentResolver;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;

/** Copies between the user's storage and the app's own. */
final class PackFiles {

    interface Progress {
        void copied(int done, int total);
    }

    private static final class Entry {
        final Uri uri;
        final File target;

        Entry(Uri uri, File target) {
            this.uri = uri;
            this.target = target;
        }
    }

    private PackFiles() {
    }

    /** Copy everything inside a picked folder into {@code target}. */
    static void copyFolder(ContentResolver from, Uri tree, File target, Progress progress) throws IOException {
        List<Entry> files = new ArrayList<>();
        list(from, tree, DocumentsContract.getTreeDocumentId(tree), target, files);
        int done = 0;
        for (Entry entry : files) {
            copyFile(from, entry.uri, entry.target);
            progress.copied(++done, files.size());
        }
    }

    static void copyFile(ContentResolver from, Uri uri, File target) throws IOException {
        makeFolder(target.getParentFile());
        try (InputStream in = from.openInputStream(uri); OutputStream out = new FileOutputStream(target)) {
            pump(in, out);
        }
    }

    static void save(ContentResolver to, File source, Uri uri) throws IOException {
        try (InputStream in = new FileInputStream(source); OutputStream out = to.openOutputStream(uri, "wt")) {
            pump(in, out);
        }
    }

    static String folderName(ContentResolver from, Uri tree) {
        return name(from, DocumentsContract.buildDocumentUriUsingTree(
                tree, DocumentsContract.getTreeDocumentId(tree)), Document.COLUMN_DISPLAY_NAME);
    }

    static String fileName(ContentResolver from, Uri uri) {
        return name(from, uri, OpenableColumns.DISPLAY_NAME);
    }

    /** A name another app supplied, made safe to use as a file name here. */
    static String clean(String name) {
        String safe = name.replaceAll("[<>:\"/\\\\|?*\\x00-\\x1f]", "_");
        return safe.isEmpty() || safe.equals(".") || safe.equals("..") ? "_" : safe;
    }

    private static String name(ContentResolver from, Uri uri, String column) {
        try (Cursor row = from.query(uri, new String[]{column}, null, null, null)) {
            if (row != null && row.moveToFirst() && row.getString(0) != null) {
                return clean(row.getString(0));
            }
        }
        return "Pack";
    }

    private static void list(ContentResolver from, Uri tree, String folder, File target, List<Entry> out)
            throws IOException {
        Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, folder);
        String[] columns = {Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME, Document.COLUMN_MIME_TYPE};
        try (Cursor row = from.query(children, columns, null, null, null)) {
            if (row == null) {
                throw new IOException("the folder could not be read");
            }
            while (row.moveToNext()) {
                File file = new File(target, clean(row.getString(1)));
                if (Document.MIME_TYPE_DIR.equals(row.getString(2))) {
                    list(from, tree, row.getString(0), file, out);
                } else {
                    out.add(new Entry(DocumentsContract.buildDocumentUriUsingTree(tree, row.getString(0)), file));
                }
            }
        }
    }

    private static void makeFolder(File folder) throws IOException {
        if (!folder.isDirectory() && !folder.mkdirs()) {
            throw new IOException("there is not enough free space");
        }
    }

    private static void pump(InputStream in, OutputStream out) throws IOException {
        if (in == null || out == null) {
            throw new IOException("the file could not be opened");
        }
        byte[] buffer = new byte[1 << 18];
        for (int n; (n = in.read(buffer)) > 0; ) {
            out.write(buffer, 0, n);
        }
    }
}
