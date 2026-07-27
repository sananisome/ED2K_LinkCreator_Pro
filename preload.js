/**
 * preload.js - Electron Secure Preload Script
 * ============================================
 * Exposes safe IPC channels to the Renderer process.
 */

const { contextBridge, ipcRenderer, webUtils } = require('electron');

contextBridge.exposeInMainWorld('electronAPI', {
    // Dialogs
    selectFiles: () => ipcRenderer.invoke('dialog:selectFiles'),
    selectFolder: () => ipcRenderer.invoke('dialog:selectFolder'),
    saveFile: (defaultName, content) => ipcRenderer.invoke('dialog:saveFile', defaultName, content),

    // File operations
    hashFile: (jobId, filePath, options) => ipcRenderer.invoke('ed2k:hashFile', jobId, filePath, options),
    cancelHashing: () => ipcRenderer.invoke('ed2k:cancelHashing'),
    collectDroppedFiles: (...files) => {
        const paths = files.map(file => webUtils.getPathForFile(file)).filter(Boolean);
        return ipcRenderer.invoke('fs:collectFiles', paths);
    },
    copyToClipboard: (text) => ipcRenderer.invoke('sys:copyToClipboard', text),

    // Progress Listener
    onProgress: (callback) => {
        const handler = (_event, data) => callback(data);
        ipcRenderer.on('ed2k:progress', handler);
        return () => ipcRenderer.removeListener('ed2k:progress', handler);
    }
});
