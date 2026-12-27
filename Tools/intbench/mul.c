#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
typedef uint32_t digit; typedef uint64_t twodigits; typedef ptrdiff_t S;
#define SH 30
#define M ((digit)((1u<<30)-1))
#define NI __attribute__((noinline))
#define MIN(a,b) ((a)<(b)?(a):(b))
NI void sq_old(digit*z,const digit*a,S n){
    memset(z,0,2*n*sizeof(digit)); const digit*paend=a+n;
    for(S i=0;i<n;i++){ twodigits carry,f=a[i]; digit*pz=z+(i<<1); const digit*pa=a+i+1;
        carry=*pz+f*f; *pz++=(digit)(carry&M); carry>>=SH; f<<=1;
        while(pa<paend){carry+=*pz+*pa++*f; *pz++=(digit)(carry&M); carry>>=SH;}
        if(carry){carry+=*pz;*pz=(digit)(carry&M);carry>>=SH; if(carry)pz[1]=(digit)carry;} } }
#define COLS 16
#define ROWS 15
static inline void addtile(digit*pz,const uint64_t*acc,S n){
    uint64_t carry=0; S k; for(k=0;k<n;k++){carry+=acc[k]+pz[k];pz[k]=(digit)(carry&M);carry>>=SH;}
    for(;carry;k++){carry+=pz[k];pz[k]=(digit)(carry&M);carry>>=SH;} }
NI void sq_tiles(digit*z,const digit*a,S n){
    memset(z,0,2*n*sizeof(digit));
    for(S j=0;j<n;j+=COLS){ S cols=MIN(n-j,COLS); digit bb[COLS]; memcpy(bb,a+j,cols*4); memset(bb+cols,0,(COLS-cols)*4);
        for(S i=0;i<n;i+=ROWS){ S rows=MIN(n-i,ROWS); uint64_t acc[ROWS+COLS]={0};
            for(S r=0;r<rows;r++){uint64_t f=a[i+r]; for(int c=0;c<COLS;c++)acc[r+c]+=f*bb[c];}
            addtile(z+i+j,acc,rows+cols-1);} } }

NI void mul_old(digit*z,const digit*a,S na,const digit*b,S nb){
    for(S i=0;i<na;i++){twodigits carry=0,f=a[i];digit*pz=z+i;const digit*pb=b,*pe=b+nb;
        while(pb<pe){carry+=(i?*pz:0)+*pb++*f;*pz++=(digit)(carry&M);carry>>=SH;} *pz=(digit)carry;} }
NI void mul_tiles(digit*z,const digit*a,S na,const digit*b,S nb){
    memset(z,0,(na+nb)*4);
    for(S j=0;j<nb;j+=COLS){S cols=MIN(nb-j,COLS);digit bb[COLS];memcpy(bb,b+j,cols*4);memset(bb+cols,0,(COLS-cols)*4);
        for(S i=0;i<na;i+=ROWS){S rows=MIN(na-i,ROWS);uint64_t acc[ROWS+COLS]={0};
            for(S r=0;r<rows;r++){uint64_t f=a[i+r];for(int c=0;c<COLS;c++)acc[r+c]+=f*bb[c];}
            addtile(z+i+j,acc,rows+cols-1);}}}
static inline void row(digit*z,twodigits f,const digit*b,S n){twodigits carry=0;const digit*e=b+n;
    while(b<e){carry+=*z+*b++*f;*z++=(digit)(carry&M);carry>>=SH;} while(carry){carry+=*z;*z++=(digit)(carry&M);carry>>=SH;}}
#define HM(NAME,R,CC) NI void NAME(digit*z,const digit*a,S na,const digit*b,S nb){ \
    memset(z,0,(na+nb)*4); S i=0,e=nb%CC; \
    for(;na-i>=R;i+=R){ if(e)for(int r=0;r<R;r++)row(z+i+r,a[i+r],b,e); \
        for(S j=e;j<nb;j+=CC){uint64_t acc[R+CC]={0};const digit*bb=b+j; \
            for(int r=0;r<R;r++){digit f=a[i+r];for(int c=0;c<CC;c++)acc[r+c]+=(uint64_t)f*bb[c];} addtile(z+i+j,acc,R+CC-1);} } \
    for(;i<na;i++)row(z+i,a[i],b,nb); }
HM(m15x8,15,8)
HM(m8x8,8,8)
HM(m7x8,7,8)
HM(m8x16,8,16)
typedef void(*F)(digit*,const digit*,S,const digit*,S);
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e9+t.tv_nsec;}
int main(void){
    struct{const char*n;F f;}v[]={{"old",mul_old},{"tiles",mul_tiles},{"15x8",m15x8},{"8x8",m8x8},{"7x8",m7x8},{"8x16",m8x16}}; int V=6;
    S sz[]={4,6,8,10,12,14,16,18,20,24,28,30,33,36,40,50,64,70}; static digit a[200],b[400],z[400],w[400];
    for(int t=0;t<20000;t++){S n=1+rand()%150,nb=n+rand()%40; for(S i=0;i<nb;i++)b[i]=t%7?((unsigned)rand()&M):M; for(S i=0;i<n;i++)a[i]=t%3?((unsigned)rand()&M):M; if(t%5==0)for(S i=0;i<n/2;i++)a[rand()%n]=t&1?0:M; mul_old(z,a,n,b,nb); for(int k=1;k<V;k++){memset(w,0xff,sizeof w);v[k].f(w,a,n,b,nb); if(memcmp(z,w,(n+nb)*4)){printf("WRONG %s n=%d\n",v[k].n,(int)n);return 1;}}}
    for(int i=0;i<200;i++)a[i]=(unsigned)rand()&M,b[i]=(unsigned)rand()&M;
    printf("%6s","n");for(int k=0;k<V;k++)printf("%9s",v[k].n);puts("   (ns; then speed vs old)");
    for(int s=0;s<18;s++){S n=sz[s];double t0[8]; for(int k=0;k<V;k++){t0[k]=1e18; int it=300000/(n*n)+10; for(int r=0;r<40;r++){double t=now();for(int i=0;i<it;i++){v[k].f(z,a,n,b,n);__asm__ volatile(""::: "memory");}t=(now()-t)/it;if(t<t0[k])t0[k]=t;}}
        printf("%6d",(int)n);for(int k=0;k<V;k++)printf("%9.1f",t0[k]);printf("  |");for(int k=1;k<V;k++)printf("%6.2f",t0[0]/t0[k]);puts("");}
}
