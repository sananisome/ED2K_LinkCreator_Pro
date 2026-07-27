/**
 * main.js - Electron Main Process
 * ================================
 * Window management, IPC handlers, native file dialogs.
 */

const { app, BrowserWindow, ipcMain, dialog, clipboard } = require('electron');
const path = require('path');
const fs = require('fs');
const { calculateEd2kLink } = require('./src/ed2k');
const { collectFiles } = require('./src/files');

let mainWindow = null;
let currentCancelFlag = false;

function createWindow() {
    mainWindow = new BrowserWindow({
        width: 1060,
        height: 720,
        minWidth: 920,
        minHeight: 640,
        title: 'ED2K LinkCreator Pro',
        icon: path.join(__dirname, 'assets', 'app-icon.ico'),
        backgroundColor: '#f1f5f9',
        show: false,
        webPreferences: {
            preload: path.join(__dirname, 'preload.js'),
            nodeIntegration: false,
            contextIsolation: true,
            sandbox: false
        }
    });

    mainWindow.setMenuBarVisibility(false);
    mainWindow.loadFile(path.join(__dirname, 'src', 'index.html'));

    mainWindow.once('ready-to-show', () => {
        mainWindow.show();
    });
}

app.whenReady().then(() => {
    createWindow();

    app.on('activate', () => {
        if (BrowserWindow.getAllWindows().length === 0) createWindow();
    });
});

app.on('window-all-closed', () => {
    if (process.platform !== 'darwin') app.quit();
});

// IPC Handlers
ipcMain.handle('dialog:selectFiles', async () => {
    const result = await dialog.showOpenDialog(mainWindow, {
        title: '选择要计算 ED2K 的文件',
        properties: ['openFile', 'multiSelections']
    });
    if (result.canceled) return [];
    return collectFiles(result.filePaths);
});

ipcMain.handle('dialog:selectFolder', async () => {
    const result = await dialog.showOpenDialog(mainWindow, {
        title: '选择包含文件的文件夹',
        properties: ['openDirectory']
    });
    if (result.canceled || result.filePaths.length === 0) return [];
    return collectFiles(result.filePaths);
});

ipcMain.handle('dialog:saveFile', async (_event, defaultName, content) => {
    const result = await dialog.showSaveDialog(mainWindow, {
        title: '保存结果文件',
        defaultPath: defaultName,
        filters: [{ name: 'Text / Formatted', extensions: ['txt', 'html', 'csv', 'md'] }]
    });
    if (result.canceled || !result.filePath) return false;
    await fs.promises.writeFile(result.filePath, content, 'utf-8');
    return true;
});

ipcMain.handle('fs:collectFiles', (_event, entryPaths) => {
    return collectFiles(entryPaths);
});

ipcMain.handle('sys:copyToClipboard', (_event, text) => {
    clipboard.writeText(text);
    return true;
});

ipcMain.handle('ed2k:cancelHashing', () => {
    currentCancelFlag = true;
    return true;
});

ipcMain.handle('ed2k:hashFile', async (_event, jobId, filePath, options) => {
    currentCancelFlag = false;

    const progressCb = (doneBytes, totalBytes) => {
        if (currentCancelFlag) {
            throw new Error('HASH_CANCELLED');
        }
        if (mainWindow && !mainWindow.isDestroyed()) {
            mainWindow.webContents.send('ed2k:progress', {
                jobId,
                doneBytes,
                totalBytes
            });
        }
    };

    try {
        const link = await calculateEd2kLink(filePath, options, progressCb);
        return { success: true, link };
    } catch (err) {
        if (err.message === 'HASH_CANCELLED') {
            return { success: false, cancelled: true };
        }
        return { success: false, error: err.message };
    }
});
