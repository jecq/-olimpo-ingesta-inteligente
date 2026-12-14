import 'dart:io';

import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:sqflite/sqflite.dart';

import '../../domain/models/offline_capture_item.dart';

class OfflineQueueDb {
  static const String _dbName = 'olimpo_campo_queue.db';
  static const String _tableName = 'offline_captures';
  static const int _dbVersion = 2;

  Database? _database;

  Future<Database> get _db async {
    if (_database != null) return _database!;
    final dbDir = await getDatabasesPath();
    final dbPath = p.join(dbDir, _dbName);
    _database = await openDatabase(
      dbPath,
      version: _dbVersion,
      onCreate: (db, version) async {
        await db.execute('''
          CREATE TABLE $_tableName (
            id TEXT PRIMARY KEY,
            image_path TEXT NOT NULL,
            seller_id TEXT NOT NULL,
            zone TEXT NOT NULL,
            asset_type TEXT NOT NULL DEFAULT 'BUSINESS_CARD',
            idempotency_key TEXT NOT NULL DEFAULT '',
            lat REAL,
            lng REAL,
            status TEXT NOT NULL,
            retry_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            ingestion_id TEXT,
            commercial_name TEXT,
            target_saas TEXT,
            last_error TEXT
          )
        ''');
        await db.execute(
          'CREATE INDEX idx_offline_captures_status ON $_tableName (status, created_at)',
        );
      },
      onUpgrade: (db, oldVersion, newVersion) async {
        if (oldVersion < 2) {
          await db.execute(
            "ALTER TABLE $_tableName ADD COLUMN asset_type TEXT NOT NULL DEFAULT 'BUSINESS_CARD'",
          );
          await db.execute(
            "ALTER TABLE $_tableName ADD COLUMN idempotency_key TEXT NOT NULL DEFAULT ''",
          );
        }
      },
    );
    return _database!;
  }

  /// Copia la foto a almacenamiento persistente de la app para que el SO no la elimine.
  Future<String> persistImageFile(File sourceFile, String captureId) async {
    final docsDir = await getApplicationDocumentsDirectory();
    final capturesDir = Directory(p.join(docsDir.path, 'offline_captures'));
    if (!await capturesDir.exists()) {
      await capturesDir.create(recursive: true);
    }
    final ext = p.extension(sourceFile.path).isNotEmpty
        ? p.extension(sourceFile.path)
        : '.jpg';
    final targetPath = p.join(capturesDir.path, '$captureId$ext');
    if (sourceFile.path == targetPath) return targetPath;
    final copied = await sourceFile.copy(targetPath);
    return copied.path;
  }

  Future<void> upsert(OfflineCaptureItem item) async {
    final db = await _db;
    await db.insert(
      _tableName,
      item.toMap(),
      conflictAlgorithm: ConflictAlgorithm.replace,
    );
  }

  Future<List<OfflineCaptureItem>> listAll() async {
    final db = await _db;
    final rows = await db.query(
      _tableName,
      orderBy: 'created_at DESC',
    );
    return rows.map(OfflineCaptureItem.fromMap).toList();
  }

  Future<List<OfflineCaptureItem>> listPendingOrFailed() async {
    final db = await _db;
    final rows = await db.query(
      _tableName,
      where: 'status IN (?, ?)',
      whereArgs: [
        OfflineCaptureStatus.pending.dbValue,
        OfflineCaptureStatus.failed.dbValue,
      ],
      orderBy: 'created_at ASC',
    );
    return rows.map(OfflineCaptureItem.fromMap).toList();
  }

  Future<void> deleteById(String id) async {
    final db = await _db;
    await db.delete(_tableName, where: 'id = ?', whereArgs: [id]);
  }

  Future<void> clearSynced() async {
    final db = await _db;
    await db.delete(
      _tableName,
      where: 'status = ?',
      whereArgs: [OfflineCaptureStatus.synced.dbValue],
    );
  }
}
