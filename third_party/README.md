# 构建所需子集

zlib-1.3.1 来自原版 1.3.1 的 C 源码与头文件，保留 LICENSE 与 README，用于构建 Windows 版。jxl/include 与 jxl/lib 来自 MSYS2 UCRT64 libjxl 0.11.2-4 的头文件和导入库，jxl/linux 为 Debian 13 的 libjxl 开发头。参见 jxl/LICENSE、lab/licenses。预编译运行程序从 lab 就地加载 Windows DLL，tools/build.py 在重新编译时将这些库复制到新构建目录。FLZ 源码独立放在上级 flz 目录，含完整 MIT 许可。
