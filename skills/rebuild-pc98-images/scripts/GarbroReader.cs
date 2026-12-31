// SPDX-License-Identifier: GPL-2.0-only
// Built in a disposable directory with the user's Windows .NET Framework compiler.
// Only numeric filenames leave this process. Never call ArcFile.Extract.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows.Media.Imaging;
using GameRes;

internal static class GarbroReader
{
    private static readonly JavaScriptSerializer Json = new JavaScriptSerializer();
    private static long remaining;

    private static void Spend(long bytes)
    {
        if (bytes < 0 || bytes > remaining)
            throw new InvalidDataException("Output exceeds --max-bytes");
        remaining -= bytes;
    }

    // OpenEntry may decompress the resource. Only ALD verification expects the stored length.
    private static string ReadEntry(ArcFile archive, Entry entry, string destination)
    {
        bool verify = destination == null;
        using (var input = archive.OpenEntry(entry))
        using (var output = verify ? Stream.Null : new FileStream(destination, FileMode.CreateNew, FileAccess.Write))
        using (var hash = SHA256.Create())
        {
            var buffer = new byte[65536];
            long size = 0;
            int read;
            while ((read = input.Read(buffer, 0, buffer.Length)) > 0)
            {
                Spend(read);
                size += read;
                if (verify && size > entry.Size)
                    throw new InvalidDataException("ALD entry exceeds its declared size");
                hash.TransformBlock(buffer, 0, read, buffer, 0);
                output.Write(buffer, 0, read);
            }
            if (verify && size != entry.Size)
                throw new InvalidDataException("Short ALD entry");
            hash.TransformFinalBlock(buffer, 0, 0);
            return BitConverter.ToString(hash.Hash).Replace("-", "").ToLowerInvariant();
        }
    }

    private static object Preview(IImageDecoder decoder, string path)
    {
        var info = decoder.Info;
        if (info == null || info.Width == 0 || info.Height == 0 ||
            (ulong)info.Width * info.Height > 16777216)
            throw new InvalidDataException("Invalid dimensions or image exceeds 16 megapixels");
        var image = decoder.Image;
        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(image.Bitmap));
        using (var output = new FileStream(path, FileMode.CreateNew, FileAccess.Write))
        {
            encoder.Save(output);
            Spend(output.Length);
        }
        return new { width = image.Width, height = image.Height, x = image.OffsetX, y = image.OffsetY,
                     depth = image.BPP, format = decoder.SourceFormat == null ? "" : decoder.SourceFormat.Tag };
    }

    private static void ReadArchive(string mode, string path, TextWriter writer)
    {
        var selected = new HashSet<int>();
        foreach (var line in File.ReadLines("indices.txt"))
            selected.Add(int.Parse(line, CultureInfo.InvariantCulture));
        using (var archive = ArcFile.TryOpen(path))
        {
            if (archive == null)
                throw new InvalidDataException("Unrecognized archive or unavailable format plugin");
            if (mode == "verify-ald" && archive.Tag != "ALD")
                throw new InvalidDataException("Expected ALD");
            if (archive.Dir.Count > 100000)
                throw new InvalidDataException("Archive exceeds 100000 entries");
            writer.WriteLine(Json.Serialize(new { tag = archive.Tag, count = archive.Dir.Count }));
            int index = 0;
            foreach (var entry in archive.Dir)
            {
                string file = "data/" + index.ToString("D6", CultureInfo.InvariantCulture);
                string hash = null;
                object image = null;
                if (mode == "verify-ald")
                    hash = ReadEntry(archive, entry, null);
                else if (selected.Count == 0 || selected.Contains(index))
                {
                    if (mode == "extract")
                        hash = ReadEntry(archive, entry, file + ".bin");
                    else if (mode == "png")
                        using (var decoder = archive.OpenImage(entry))
                            image = Preview(decoder, file + ".png");
                }
                writer.WriteLine(Json.Serialize(new { index, name = entry.Name, type = entry.Type,
                    offset = entry.Offset, size = entry.Size, sha256 = hash, image }));
                ++index;
            }
        }
    }

    [STAThread]
    public static int Main(string[] args)
    {
        Console.OutputEncoding = new UTF8Encoding(false);
        try
        {
            remaining = long.Parse(args[2], CultureInfo.InvariantCulture);
            using (var writer = new StreamWriter("result.jsonl", false, new UTF8Encoding(false)))
            {
                if (args[0] == "image")
                {
                    using (var decoder = ImageFormatDecoder.Create(VFS.OpenBinaryStream(args[1])))
                        writer.WriteLine(Json.Serialize(Preview(decoder, "data/image.png")));
                }
                else
                    ReadArchive(args[0], args[1], writer);
            }
            return 0;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error.GetBaseException().Message);
            return 1;
        }
    }
}
