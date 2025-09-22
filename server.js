// server.js - WebRTC signaling server
const express = require("express");
const http = require("http");
const { Server } = require("socket.io");

const app = express();
const server = http.createServer(app);
const io = new Server(server, {
  cors: { origin: "*" } // allow any origin for testing
});

io.on("connection", (socket) => {
  console.log("🔗 A user connected:", socket.id);

  socket.on("join-room", ({ roomId, userType, userId }) => {
    socket.join(roomId);
    console.log(`📢 ${userType} (${userId}) joined room ${roomId}`);
    socket.to(roomId).emit("user-joined", { userId, userType });
  });

  socket.on("signal", ({ roomId, data }) => {
    socket.to(roomId).emit("signal", { data });
  });

  socket.on("leave-room", ({ roomId }) => {
    socket.leave(roomId);
    console.log(`🚪 A user left room ${roomId}`);
    socket.to(roomId).emit("user-left", { userId: socket.id });
  });

  socket.on("disconnect", () => {
    console.log("❌ User disconnected:", socket.id);
  });
});

const PORT = 3001;
server.listen(PORT, () => {
  console.log(`✅ Signaling server running on http://localhost:${PORT}`);
});
